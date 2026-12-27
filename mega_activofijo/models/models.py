# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class ActivoFijo(models.Model):
    _inherit = 'account.asset'

    employee_id = fields.Many2one('hr.employee', string='Responsable', check_company=True)
    departamento = fields.Char(related='employee_id.department_id.name', string="Departamento")

    marca = fields.Char(string='Marca',)
    modelo = fields.Char(string='Modelo',)
    serie = fields.Char(string='Serie',)
    descripcion = fields.Text(string='Descripción',)



    @api.constrains('employee_id','company_id')
    def _check_asset_employee_company(self):
        for asset in self:
            if asset.employee_id.company_id and asset.employee_id.company_id != asset.company_id:
                raise ValidationError(_('El responsable debe pertenecer a la empresa del activo.'))
