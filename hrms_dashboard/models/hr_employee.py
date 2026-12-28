from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    @api.model
    def check_user_group(self):
        return self.env.user.has_group('hr.group_hr_manager')

    @api.model
    def megatk_hr_dashboard_summary(self):
        if not self.check_user_group():
            raise AccessError(_("Solo gerencia de recursos humanos puede consultar este tablero."))
        company=self.env.company
        today=fields.Date.context_today(self)
        employees=self.search_count([('company_id','=',company.id),('active','=',True)])
        leaves=self.env['hr.leave']
        pending=approved=None
        if leaves.has_access('read'):
            scope=[('employee_id.company_id','=',company.id)]
            pending=leaves.search_count(scope+[('state','in',['confirm','validate1'])])
            approved=leaves.search_count(scope+[('state','=','validate'),
                ('request_date_from','<=',today),('request_date_to','>=',today)])
        return {'company':company.display_name,'employee_count':employees,
                'pending_leave_count':pending,'approved_leave_today_count':approved,
                'as_of':fields.Date.to_string(today)}

    def _megatk_old_dashboard_disabled(self):
        raise UserError(_("Use el tablero de RRHH actualizado o la aplicacion nativa autorizada."))

    def attendance_manual(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_user_employee_details(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_upcoming(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_dept_employee(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_department_leave(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_work_days_dashboard(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def employee_leave_trend(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def join_resign_trends(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_attrition_rate(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_employee_skill(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()

    def get_employee_project_tasks(self, *args, **kwargs):
        return self._megatk_old_dashboard_disabled()
