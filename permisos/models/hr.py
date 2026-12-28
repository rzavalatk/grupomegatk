from odoo import fields, models, _
from odoo.exceptions import UserError


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    permisos_dias = fields.Integer(string='Días históricos', copy=False, readonly=True, groups='hr.group_hr_user')
    permisos_horas = fields.Integer(string='Horas históricas', copy=False, readonly=True, groups='hr.group_hr_user')
    permisos_minutos = fields.Integer(string='Minutos históricos', copy=False, readonly=True, groups='hr.group_hr_user')
    fecha_ingreso = fields.Date(string='Fecha de ingreso histórica', readonly=True, groups='hr.group_hr_user')

    def write(self, vals):
        if {'permisos_dias','permisos_horas','permisos_minutos','fecha_ingreso'} & vals.keys():
            raise UserError(_('Los saldos históricos no se editan sin conciliación.'))
        return super().write(vals)
