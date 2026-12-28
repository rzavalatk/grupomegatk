from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class HrAttendance(models.Model):
    _inherit = 'hr.attendance'

    # Preserve the legacy stored company rather than silently recomputing historical records.
    company_id = fields.Many2one('res.company', string='Compa\u00f1\u00eda', copy=False, readonly=True,
                                index=True, help='Company recorded when the attendance was created.')

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(v) for v in vals_list]
        for vals in vals_list:
            employee = self.env['hr.employee'].browse(vals.get('employee_id')) or self._default_employee()
            if not employee:
                continue
            company = employee.company_id
            if not company or (vals.get('company_id') and vals['company_id'] != company.id):
                raise AccessError(_('Attendance company must match the employee.'))
            if not self.env.su and company != self.env.company:
                raise AccessError(_('Switch to the employee company before recording attendance.'))
            vals['company_id'] = company.id
        return super().create(vals_list)

    def write(self, vals):
        if 'company_id' in vals:
            if any(vals['company_id'] != a.company_id.id for a in self):
                raise AccessError(_('Attendance company cannot be reassigned. Review historical exceptions separately.'))
        if 'employee_id' in vals:
            employee = self.env['hr.employee'].browse(vals['employee_id'])
            if any(employee.company_id != a.company_id for a in self):
                raise AccessError(_('Attendance cannot be moved to another company.'))
        return super().write(vals)
