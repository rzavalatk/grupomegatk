from odoo import api, fields, models, _
from odoo.exceptions import UserError


class WizardInMarking(models.TransientModel):
    _name = 'making.inside'
    _description = 'Ingreso de marcaciones (legado)'
    marking_ids = fields.Many2many('hr.employee','user_id',string='Empleados')
    more_one_day = fields.Boolean('Rango de fechas')
    one_time = fields.Boolean('Solo una marcacion')
    date_init = fields.Date('Fecha inicial')
    date_end = fields.Date('Fecha final')
    date = fields.Date('Fecha a ingresar')

    @api.model
    def create_marking(self, vals):
        raise UserError(_('No se generan marcaciones ficticias. Registre la fecha y hora real en Marcaciones.'))
