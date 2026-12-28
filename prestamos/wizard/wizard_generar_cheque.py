from odoo import api, fields, models
from odoo.exceptions import UserError

class WizardGenerarCheque(models.TransientModel):
    _name = 'prestamos.wizard.cheque'
    _description = 'description'
    fecha = fields.Date('Fecha de cheque/transferencia', required=True, readonly=True)
    name = fields.Char('Descripción del cheque', required=True, readonly=True)
    company_id = fields.Many2one('res.company', 'Empresa', required=True, readonly=True)
    banco_id = fields.Many2one('account.journal', 'Banco', required=True, readonly=True)
    monto = fields.Float('Total', readonly=True)
    doc_type = fields.Selection([('check', 'Cheque'), ('transference', 'Transferencia')], string='Tipo de Transacción', required=True, readonly=True)
    currency_id = fields.Many2one('res.currency', 'Moneda', domain=[('active', '=', True)], readonly=True)
    es_moneda_base = fields.Boolean('Es moneda base', readonly=True)
    currency_rate = fields.Float('Tasa de Cambio', readonly=True)

    def onchangecurrency(self, *args, **kwargs):
        return self._legacy_blocked()

    def get_total(self, *args, **kwargs):
        return self._legacy_blocked()

    def get_company(self, *args, **kwargs):
        return self._legacy_blocked()

    def generate_cheque(self, *args, **kwargs):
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
