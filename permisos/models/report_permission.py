from odoo import models, _
from odoo.exceptions import UserError


class PermissionReport(models.AbstractModel):
    _name = 'report.permisos.report_hr_employee_permission'
    _description = 'Formulario histórico de permiso'
    _table = 'legacy_permission_report'

    def _get_report_values(self, docids, data=None):
        self.env['hr.leave'].browse(docids).check_access('read')
        raise UserError(_('Formulario histórico suspendido hasta verificar tipos y saldos de vacaciones.'))
