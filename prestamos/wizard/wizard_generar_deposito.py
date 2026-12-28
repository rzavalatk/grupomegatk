from odoo import api, fields, models
from odoo.exceptions import UserError

class WizardGenerarDeposito(models.TransientModel):
    _name = 'prestamos.afiliados.wizard.deposito'
    _description = 'description'
    monto = fields.Float(string='Monto', required=True, readonly=True)
    pagos = fields.Many2one('account.account', 'Recibir depósito', required=True, readonly=True)
    description = fields.Char('Descripción', required=True, readonly=True)
    fecha = fields.Date(string='Fecha', required=True, readonly=True)
    fechavence = fields.Date(string='Vence', required=True, readonly=True)
    currency_id = fields.Many2one('res.currency', 'Moneda', readonly=True)

    def crear_factura_cxp(self, *args, **kwargs):
        return self._legacy_blocked()

    def deposito(self, *args, **kwargs):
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
