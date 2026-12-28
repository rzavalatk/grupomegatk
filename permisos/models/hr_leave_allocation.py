from odoo import fields, models


class HrLeaveAllocation(models.Model):
    _inherit = 'hr.leave.allocation'

    asig_auto = fields.Boolean(string='Asignación automática histórica', readonly=True)
