from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestLeaveAlias20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.company=cls.env.company
        cls.user=new_test_user(cls.env,login='qa_leave_mail_user',groups='hr_holidays.group_hr_holidays_employee',
            company_id=cls.company.id,company_ids=[Command.set(cls.company.ids)])
        cls.employee=cls.env['hr.employee'].create({'name':'QA leave mail employee','company_id':cls.company.id,'user_id':cls.user.id,'contract_date_start':fields.Date.today()-timedelta(days=365),'date_version':fields.Date.today()-timedelta(days=365),'work_email':'qa.employee@example.invalid'})
        cls.peer=cls.env['hr.employee'].create({'name':'QA leave mail peer','company_id':cls.company.id,'contract_date_start':fields.Date.today()-timedelta(days=365),'date_version':fields.Date.today()-timedelta(days=365)})
        cls.typ=cls.env['hr.work.entry.type'].create({'name':'QA authenticated leave','code':'QA_AUTH_LEAVE','count_as':'absence',
            'requires_allocation':False,'leave_validation_type':'hr','time_off_selectable':True})
        cls.day=fields.Date.today()+timedelta(days=14)
        while cls.day.weekday()>=5:
            cls.day+=timedelta(days=1)
        cls.model=cls.env['hr.leave'].with_user(cls.user).with_context(allowed_company_ids=cls.company.ids,tracking_disable=True,mail_create_nosubscribe=True)

    def test_inactive_alias_preserves_id_and_native_target(self):
        alias=self.env.ref('hr_leave_request_aliasing.mail_alias_hr_leave')
        self.assertFalse(alias.alias_name)
        self.assertEqual(alias.alias_model_id.model,'hr.leave')
        self.assertEqual(alias.alias_contact,'followers')

    def test_untrusted_sender_and_values_cannot_create_or_approve(self):
        before=self.env['hr.leave'].search_count([])
        msg={'subject':'SOLICITUD DE AUSENCIA','email_from':'qa.employee@example.invalid','author_id':self.user.partner_id.id,
            'body':'01/01/2027 02/01/2027','message_id':'<qa@example.invalid>'}
        for vals in (None,{'employee_id':self.peer.id,'state':'validate','work_entry_type_id':self.typ.id}):
            with self.assertRaises(UserError):
                self.env['hr.leave'].message_new(msg,vals)
        self.assertEqual(self.env['hr.leave'].search_count([]),before)

    def test_authenticated_native_request_still_works(self):
        vals={'employee_id':self.employee.id,'work_entry_type_id':self.typ.id,'request_date_from':self.day,'request_date_to':self.day,'name':'QA native leave'}
        leave=self.model.create(vals)
        self.assertEqual(leave.employee_id,self.employee)
        self.assertEqual(leave.state,'confirm')
        self.assertEqual(leave.company_id,self.company)
        self.assertEqual(leave.request_date_from,self.day)
        with self.assertRaises(AccessError),self.cr.savepoint():
            self.model.create(dict(vals,employee_id=self.peer.id))
