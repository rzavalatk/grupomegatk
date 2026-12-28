from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestHRDashboard20(TransactionCase):
    def test_native_summary_and_active_company(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        a=self.env.company
        b=self.env['res.company'].create({'name':'Synthetic HR dashboard B'})
        manager=new_test_user(self.env,login='synthetic_dashboard_manager',
            groups='hr.group_hr_manager,hr_holidays.group_hr_holidays_manager,base.group_multi_company',
            company_id=a.id,company_ids=[Command.set([a.id,b.id])])
        worker=new_test_user(self.env,login='synthetic_dashboard_worker',
            groups='base.group_user',company_id=a.id,company_ids=[Command.set(a.ids)])
        Emp=self.env['hr.employee'].with_user(manager).with_context(allowed_company_ids=[a.id,b.id])
        baseline=Emp.megatk_hr_dashboard_summary()
        self.env['hr.employee'].with_company(a).create({'name':'Synthetic A','company_id':a.id})
        self.env['hr.employee'].with_company(b).create({'name':'Synthetic B','company_id':b.id})
        result=Emp.megatk_hr_dashboard_summary()
        self.assertEqual(result['employee_count'],baseline['employee_count']+1)
        self.assertEqual(result['company'],a.display_name)
        other=Emp.with_context(allowed_company_ids=[b.id,a.id]).megatk_hr_dashboard_summary()
        self.assertEqual(other['company'],b.display_name)
        self.assertEqual(other['employee_count'],1)
        with self.assertRaises(AccessError):
            Emp.with_user(worker).with_context(allowed_company_ids=a.ids).megatk_hr_dashboard_summary()
        with self.assertRaises(UserError):
            Emp.get_user_employee_details()
        with self.assertRaises(UserError):
            Emp.attendance_manual()
        self.assertFalse(Emp.env['hr.employee.broad.factor'].search([]))
        with self.assertRaises(UserError):
            Emp.env['report.hrms_dashboard.report_broadfactor']._get_report_values([])
