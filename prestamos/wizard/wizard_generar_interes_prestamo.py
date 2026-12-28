from odoo import api, fields, models
from odoo.exceptions import UserError

class WizardGenerarfacturainteres(models.TransientModel):
    _name = 'prestamos.personal.wizard.interes'
    _description = 'description'
    pago = fields.Float(string='Pago', readonly=True)
    interes = fields.Float(string='Interes', readonly=True)
    fecha_pago = fields.Date(string='Fecha', copy=False, required=True, readonly=True)

    def factu_interes(self, *args, **kwargs):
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
