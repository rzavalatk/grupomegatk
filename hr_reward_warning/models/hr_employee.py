from odoo import api, fields, models, _
from odoo.exceptions import AccessError
from odoo.fields import Domain


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    announcement_count = fields.Integer(compute='_compute_announcement_count', string='# Anuncios')

    def _matching_announcements(self):
        self.ensure_one()
        self.check_access('read')
        if self.company_id != self.env.company:
            return self.env['hr.announcement'].browse()
        if not self.env.user.has_group('hr.group_hr_user') and self.user_id != self.env.user:
            raise AccessError(_('Only your own announcements may be viewed.'))
        today = fields.Date.today()
        audience = Domain.OR([Domain('is_announcement', '=', True),
            Domain.AND([Domain('announcement_type', '=', 'employee'), Domain('employee_ids', 'in', self.ids)]),
            Domain.AND([Domain('announcement_type', '=', 'department'), Domain('department_ids', 'in', self.department_id.ids)]),
            Domain.AND([Domain('announcement_type', '=', 'job_position'), Domain('position_ids', 'in', self.job_id.ids)])])
        return self.env['hr.announcement'].search(Domain.AND([audience, Domain('company_id', '=', self.company_id.id), Domain('state', '=', 'approved'), Domain('date_start', '<=', today), Domain('date_end', '>=', today)]))

    @api.depends_context('uid', 'company')
    def _compute_announcement_count(self):
        for employee in self:
            employee.announcement_count = len(employee._matching_announcements())

    def action_open_announcements(self):
        self.ensure_one()
        announcements = self._matching_announcements()
        return {'type': 'ir.actions.act_window', 'res_model': 'hr.announcement', 'name': _('Anuncios'),
            'view_mode': 'list,form', 'domain': [('id', 'in', announcements.ids)]}

    def announcement_view(self):
        return self.action_open_announcements()
