from odoo import api, fields, models
from odoo.exceptions import UserError

class WizardGenerarCuota(models.TransientModel):
    _name = 'prestamos.cuota.wizard.cheque'
    _description = 'Generar cuotas de prestamos'
    monto = fields.Float('Total del pago', required=True, readonly=True)
    fecha_pagado = fields.Date(string='Fecha de pago', copy=False, required=True, readonly=True)
    moratorio = fields.Boolean(string='Cobrar mora', readonly=True)

    def ingresar_pago(self, *args, **kwargs):
        return self._legacy_blocked()

    def _legacy_blocked(self):
        raise UserError('Historial de financiera de solo lectura. Conciliacion de operaciones y saldos pendiente; use el flujo Lenka validado.')

    @api.model_create_multi
    def create(self, vals_list):
        return self._legacy_blocked()

    def write(self, vals):
        return self._legacy_blocked()

    def unlink(self):
        return self._legacy_blocked()
