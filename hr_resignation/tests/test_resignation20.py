from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestResignation20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a=cls.env.company
        cls.b=cls.env['res.company'].create({'name':'QA resignation B'})
        cls.manager=new_test_user(cls.env,login='qa_resign_hr_mgr',groups='hr.group_hr_manager,base.group_multi_company',
            company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])
        cls.officer=new_test_user(cls.env,login='qa_resign_hr_officer',groups='hr.group_hr_user',
            company_id=cls.a.id,company_ids=[Command.set(cls.a.ids)])
        cls.worker=new_test_user(cls.env,login='qa_resign_worker',groups='base.group_user',
            company_id=cls.a.id,company_ids=[Command.set(cls.a.ids)])
        cls.today=fields.Date.today()
        cls.start=cls.today-timedelta(days=120)
        def employee(name,company,user=False):
            vals={'name':name,'company_id':company.id,'date_version':cls.start,'contract_date_start':cls.start}
            if user: vals['user_id']=user.id
            return cls.env['hr.employee'].with_company(company).create(vals)
        cls.employee=employee('QA own resignation',cls.a,cls.worker)
        cls.peer=employee('QA peer resignation',cls.a)
        cls.foreign=employee('QA other resignation',cls.b)
        cls.model=cls.env['hr.resignation'].with_user(cls.manager).with_context(allowed_company_ids=[cls.a.id,cls.b.id],tracking_disable=True,mail_create_nosubscribe=True)

    def _vals(self,employee):
        return {'employee_id':employee.id,'expected_revealing_date':self.today+timedelta(days=30),'reason':'QA synthetic only'}

    def test_own_request_no_unrelated_employee_or_direct_approval(self):
        worker=self.model.with_user(self.worker).with_context(allowed_company_ids=self.a.ids)
        own=worker.create(self._vals(self.employee))
        self.assertEqual(own.joined_date,self.start)
        with self.assertRaises(AccessError),self.cr.savepoint():
            worker.create(self._vals(self.peer))
        with self.assertRaises(AccessError),self.cr.savepoint():
            own.write({'state':'approved'})
        with self.assertRaises(AccessError),self.cr.savepoint():
            own.action_approve_resignation()
        own.action_confirm_resignation()
        self.assertEqual(own.state,'confirm')
        peer=self.model.create(self._vals(self.peer))
        self.assertFalse(worker.search([('id','=',peer.id)]))
        with self.assertRaises(AccessError):
            worker.browse(peer.id).read(['reason'])
        with self.assertRaises(AccessError),self.cr.savepoint():
            self.env['hr.employee'].with_user(self.worker).browse(self.peer.id).write({'name':'QA forbidden'})

    def test_current_company_manager_approval_does_not_terminate(self):
        report=self.model.create(self._vals(self.employee))
        report.action_confirm_resignation()
        with self.assertRaises(AccessError),self.cr.savepoint():
            report.with_user(self.officer).with_context(allowed_company_ids=self.a.ids).action_approve_resignation()
        with self.assertRaises(AccessError),self.cr.savepoint():
            self.model.create(self._vals(self.foreign))
        switched=self.model.with_context(allowed_company_ids=[self.b.id,self.a.id])
        self.assertFalse(switched.search([('id','=',report.id)]))
        report.action_approve_resignation()
        self.assertEqual(report.state,'approved')
        self.assertEqual(report.approved_revealing_date,self.today+timedelta(days=30))
        self.assertTrue(self.employee.active and self.worker.active)
        self.assertFalse(self.employee.contract_date_end)
        self.assertFalse(self.employee.resigned or self.employee.fired)
        self.assertEqual(self.employee.user_id,self.worker)
        self.assertFalse(self.env.ref('hr_resignation.ir_cron_employee_resignation').active)
        self.assertFalse(self.model.update_employee_status())
        with self.assertRaises(ValidationError),self.cr.savepoint():
            report.action_reset_to_draft()

    def test_duplicate_confirm_and_reject_reopen(self):
        first=self.model.create(self._vals(self.employee))
        second=self.model.create(self._vals(self.employee))
        first.action_confirm_resignation()
        with self.assertRaises(ValidationError),self.cr.savepoint():
            second.action_confirm_resignation()
        first.action_reject_resignation()
        first.action_reset_to_draft()
        self.assertEqual(first.state,'draft')
        second.action_confirm_resignation()
        self.assertEqual(second.state,'confirm')

    def test_untrusted_context_cannot_inject_protected_defaults(self):
        worker=self.model.with_user(self.worker).with_context(allowed_company_ids=self.a.ids,
            default_state='approved', default_resign_confirm_date=self.today,
            default_approved_revealing_date=self.today, default_resignation_type='fired',
            default_employee_id=self.peer.id)
        own=worker.create({'expected_revealing_date':self.today+timedelta(days=30),'reason':'QA context injection'})
        self.assertEqual(own.employee_id,self.employee)
        self.assertEqual(own.state,'draft')
        self.assertEqual(own.resignation_type,'resigned')
        self.assertFalse(own.resign_confirm_date or own.approved_revealing_date)
        with self.assertRaises(AccessError),self.cr.savepoint():
            worker.create(dict(self._vals(self.employee),state='approved'))
        with self.assertRaises(AccessError),self.cr.savepoint():
            worker.create(dict(self._vals(self.employee),resignation_type='fired'))
