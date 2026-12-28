from odoo import api, fields, models
from odoo.exceptions import UserError

class PrestamosCuotas(models.Model):
    _name = 'prestamos.cuotas'
    _description = 'Cuotas de los prestamos'
    name = fields.Char('Numero', copy=False, required=True, readonly=True)
    description = fields.Text(copy=False, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, readonly=True)
    res_partner_id = fields.Many2one('res.partner', string='Cliente', copy=False, readonly=True)
    state = fields.Selection([('draft', 'Borrador'), ('cancelado', 'Cancelado'), ('validado', 'Validado'), ('hecho', 'Hecho')], string='Estado', readonly=True)
    cuotas_prestamo_id = fields.Many2one('prestamos', 'Prestamo', copy=False, readonly=True)
    tipo = fields.Char(string='Tipo', readonly=True)
    fecha_pago = fields.Date(string='Fecha limite', copy=False, readonly=True)
    fecha_pagado = fields.Date(string='Fecha de pago', copy=False, readonly=True)
    cuota_prestamo = fields.Float(string='Cuota', copy=False, readonly=True)
    cuota_capital = fields.Float(string='Capital', copy=False, readonly=True)
    cuota_interes = fields.Float(string='Interes', copy=False, readonly=True)
    interes_generado = fields.Float(string='Interes generado', copy=False, readonly=True)
    interes_moratorio = fields.Float(string='Interes moratorio', copy=False, readonly=True)
    saldo = fields.Float(string='Saldo', copy=False, readonly=True)
    gastos = fields.Float(string='Gastos', copy=False, readonly=True)
    pago = fields.Float(string='Pago', copy=False, readonly=True)
    recibir_pagos = fields.Many2one('account.journal', 'Recibir pagos', domain=[('type', '=', 'bank')], readonly=True)
    invoice_id = fields.Many2one('account.move', 'Factura', copy=False, readonly=True)

    def back_draft(self, *args, **kwargs):
        return self._legacy_blocked()

    def action_view_invoice(self, *args, **kwargs):
        return self._legacy_blocked()

    def validar(self, *args, **kwargs):
        return self._legacy_blocked()

    def tipo(self, *args, **kwargs):
        return self._legacy_blocked()

    def cancelar(self, *args, **kwargs):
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
