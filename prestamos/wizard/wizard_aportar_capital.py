from odoo import api, fields, models
from odoo.exceptions import UserError

class WizardAporteCapital(models.TransientModel):
    _name = 'prestamos.aporte.capital'
    _description = 'description'
    abono = fields.Float('Monto a pagar', readonly=True)
    date = fields.Date('Fecha de pago', readonly=True)

    def aportar_capital(self, *args, **kwargs):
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
