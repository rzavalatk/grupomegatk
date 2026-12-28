from odoo import fields, models


class HrVersion(models.Model):
    _inherit = 'hr.version'

    emp_transfer = fields.Many2one('employee.transfer', string='Empleado Transferido', copy=False, groups='hr.group_hr_manager')
