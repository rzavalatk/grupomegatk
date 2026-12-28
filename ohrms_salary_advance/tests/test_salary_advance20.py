from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestSalaryAdvance20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a=cls.env.company
        cls.b=cls.env['res.company'].create({'name':'QA salary B'})
        cls.worker=new_test_user(cls.env,login='qa_salary_worker',groups='base.group_user',
            company_id=cls.a.id,company_ids=[Command.set(cls.a.ids)])
        cls.manager=new_test_user(cls.env,login='qa_salary_manager',groups='hr.group_hr_manager,base.group_multi_company',
            company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])
        cls.start=fields.Date.today()-timedelta(days=120)
        def emp(name, company, user=False):
            vals={'name':name,'company_id':company.id,'date_version':cls.start,'contract_date_start':cls.start}
            if user: vals['user_id']=user.id
            return cls.env['hr.employee'].with_company(company).create(vals)
        cls.own=emp('QA own salary',cls.a,cls.worker)
        cls.peer=emp('QA peer salary',cls.a)
        cls.foreign=emp('QA cross-company salary',cls.b)
        cls.model=cls.env['salary.advance'].with_user(cls.manager).with_context(
            allowed_company_ids=[cls.a.id,cls.b.id],tracking_disable=True,mail_create_nosubscribe=True)
        cls.mine=cls.model.with_user(cls.worker).with_context(allowed_company_ids=cls.a.ids)
        cls.day=fields.Date.today()

    def test_own_positive_draft_no_state_or_cross_company_injection(self):
        for vals in ({'employee_id':self.peer.id,'advance':200},{'advance':200,'state':'approve'},
                     {'advance':200,'company_id':self.b.id},{'advance':200,'exceed_condition':True}):
            with self.assertRaises(AccessError),self.cr.savepoint():
                self.mine.create(vals)
        with self.assertRaises(ValidationError),self.cr.savepoint():
            self.mine.create({'advance':-1})
        own=self.mine.with_context(default_state='approve',default_employee_id=self.peer.id,
            default_exceed_condition=True,default_company_id=self.b.id).create({'advance':100,'reason':'QA'})
        self.assertEqual(own.employee_id,self.own)
        self.assertEqual(own.state,'draft')
        self.assertEqual(own.company_id,self.a)
        self.assertFalse(own.exceed_condition)
        with self.assertRaises(AccessError),self.cr.savepoint():
            own.write({'state':'approve'})
        own.action_submit_to_manager()
        self.assertEqual(own.state,'submit')
        with self.assertRaises(ValidationError),self.cr.savepoint():
            own.write({'advance':200})
        own.action_cancel()
        self.assertEqual(own.state,'cancel')

    def test_current_company_roles_and_guarded_disbursement(self):
        peer=self.model.create({'employee_id':self.peer.id,'advance':150})
        self.assertFalse(self.mine.search([('id','=',peer.id)]))
        with self.assertRaises(AccessError):
            self.mine.browse(peer.id).read(['advance'])
        with self.assertRaises(AccessError),self.cr.savepoint():
            self.model.create({'employee_id':self.foreign.id,'advance':150})
        switched=self.model.with_context(allowed_company_ids=[self.b.id,self.a.id])
        self.assertFalse(switched.search([('id','=',peer.id)]))
        self.assertTrue(peer.employee_contract_id)
        peer.action_submit_to_manager()
        before=self.env['account.move'].search_count([])
        with self.assertRaises(UserError):
            peer.approve_request()
        with self.assertRaises(UserError):
            peer.approve_request_acc_dept()
        self.assertEqual(self.env['account.move'].search_count([]),before)
        self.assertEqual(peer.state,'submit')
        with self.assertRaises(AccessError):
            peer.unlink()
        peer.action_reject()
        self.assertEqual(peer.state,'reject')

    def test_duplicate_month_includes_year(self):
        first=self.mine.create({'advance':100,'date':self.day})
        second=self.mine.create({'advance':200,'date':self.day})
        first.action_submit_to_manager()
        with self.assertRaises(ValidationError),self.cr.savepoint():
            second.action_submit_to_manager()
        from dateutil.relativedelta import relativedelta
        prior=self.mine.create({'advance':50,'date':self.day-relativedelta(years=1)})
        prior.action_submit_to_manager()
        self.assertEqual(prior.state,'submit')
