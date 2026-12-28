from datetime import timedelta
from odoo import Command, fields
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
            groups='hr_holidays.group_hr_holidays_employee',company_id=a.id,company_ids=[Command.set(a.ids)])
        worker_b=new_test_user(self.env,login='synthetic_dashboard_worker_b',
            groups='hr_holidays.group_hr_holidays_employee',company_id=b.id,company_ids=[Command.set(b.ids)])
        Emp=self.env['hr.employee'].with_user(manager).with_context(allowed_company_ids=[a.id,b.id])
        baseline=Emp.megatk_hr_dashboard_summary()
        day=fields.Date.today()+timedelta(days=14)
        while day.weekday()>=5:
            day+=timedelta(days=1)
        start=day-timedelta(days=365)
        a_emp=self.env['hr.employee'].with_company(a).create({'name':'Synthetic A','company_id':a.id,'user_id':worker.id,'contract_date_start':start,'date_version':start})
        b_emp=self.env['hr.employee'].with_company(b).create({'name':'Synthetic B','company_id':b.id,'user_id':worker_b.id,'contract_date_start':start,'date_version':start})
        typ=self.env['hr.work.entry.type'].create({'name':'Synthetic HR dashboard leave','code':'QA_HR_DASH','count_as':'absence',
            'requires_allocation':False,'leave_validation_type':'hr','time_off_selectable':True})
        for employee in (a_emp,b_emp):
            leave=self.env['hr.leave'].with_user(employee.user_id).with_context(allowed_company_ids=employee.company_id.ids,tracking_disable=True,mail_create_nosubscribe=True).create({
                'employee_id':employee.id,'work_entry_type_id':typ.id,'request_date_from':day,'request_date_to':day,'name':'Synthetic dashboard leave'})
            self.assertEqual(leave.state,'confirm')
        result=Emp.megatk_hr_dashboard_summary()
        self.assertEqual(result['employee_count'],baseline['employee_count']+1)
        self.assertEqual(result['company'],a.display_name)
        self.assertEqual(result['pending_leave_count'],baseline['pending_leave_count']+1)
        self.assertEqual(result['approved_leave_today_count'],baseline['approved_leave_today_count'])
        other=Emp.with_context(allowed_company_ids=[b.id,a.id]).megatk_hr_dashboard_summary()
        self.assertEqual(other['company'],b.display_name)
        self.assertEqual(other['employee_count'],1)
        self.assertEqual(other['pending_leave_count'],1)
        self.assertEqual(other['approved_leave_today_count'],0)
        with self.assertRaises(AccessError):
            Emp.with_user(worker).with_context(allowed_company_ids=a.ids).megatk_hr_dashboard_summary()
        with self.assertRaises(UserError):
            Emp.get_user_employee_details()
        with self.assertRaises(UserError):
            Emp.attendance_manual()
        self.assertFalse(Emp.env['hr.employee.broad.factor'].search([]))
        with self.assertRaises(UserError):
            Emp.env['report.hrms_dashboard.report_broadfactor']._get_report_values([])
