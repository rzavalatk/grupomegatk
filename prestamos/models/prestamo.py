from odoo import api, fields, models
from odoo.exceptions import UserError

class Prestamos(models.Model):
    _name = 'prestamos'
    _description = 'Prestamos'
    _order = 'id desc'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    name = fields.Char('Numero', copy=False, readonly=True)
    description = fields.Text('Descripción', copy=False, readonly=True)
    fecha_inicio = fields.Datetime(string='Fecha de inicio', required=True, readonly=True)
    fecha_final = fields.Datetime(string='Fecha final', index=True, readonly=True)
    equipo = fields.Char('Equipo', readonly=True)
    precio_a = fields.Float(string='Precio A', readonly=True)
    precio_m = fields.Float(string='Precio M', readonly=True)
    prima = fields.Float(string='Prima', readonly=True)
    utilidad = fields.Float(string='Utilidad', compute='_unavailable_balance', readonly=True)
    monto_cxp = fields.Float(string='Monto a pagar', compute='_unavailable_balance', readonly=True)
    monto_cxc = fields.Float(string='Monto a financiar', readonly=True)
    monto_personal = fields.Float(string='Monto a financiar', readonly=True)
    monto_finan = fields.Float(string='Monto a financiar', readonly=True)
    monto_restante = fields.Float(string='Capital restante', copy=False, readonly=True)
    interes_generado = fields.Float(string='Interes a cobrar', copy=False, readonly=True)
    gasto_prestamo = fields.Float(string='Gasto', copy=False, readonly=True)
    cuota_prestamo = fields.Float(string='Cuota', copy=False, readonly=True)
    cuota_inicial = fields.Float(string='Cuota inicial', copy=False, readonly=True)
    tasa = fields.Float(string='Tasa', copy=False, readonly=True)
    payment_term_id = fields.Many2one('account.payment.term', string='Plazo de pago', required=True, readonly=True)
    meses_cred = fields.Integer(string='Mes', required=True, readonly=True)
    tipo_prestamo = fields.Selection([('financiamiento', 'Financiamiento'), ('personal', 'Personal')], readonly=True)
    currency_id = fields.Many2one('res.currency', 'Moneda', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, readonly=True)
    res_partner_id = fields.Many2one('res.partner', string='Cliente', required=True, readonly=True)
    res_partner_prov_id = fields.Many2one('res.partner', string='Proveedor', readonly=True)
    state = fields.Selection([('draft', 'Borrador'), ('cancelado', 'Cancelado'), ('validado', 'Validado'), ('desembolso', 'Desembolsado'), ('proceso', 'En proceso'), ('finalizado', 'Finalizado')], string='Estado', copy=False, readonly=True)
    sequence_id = fields.Many2one('ir.sequence', 'Fiscal Number', readonly=True)
    cuotas_id = fields.One2many('prestamos.cuotas', 'cuotas_prestamo_id', 'Cuotas de prestamo', copy=False, readonly=True)
    banco_id = fields.Many2one('banks.check', 'Cheque/Transferencia', copy=False, readonly=True)
    invoice_cxc_ids = fields.Many2many('account.move', string='Facturas cxc', copy=False, readonly=True)
    payment_ids = fields.Many2many('account.payment', string='Pagos', copy=False, readonly=True)
    recibir_pagos = fields.Many2one('account.journal', 'Recibir pagos', domain=[('type', '=', 'bank')], required=True, readonly=True)
    producto_gasto_id = fields.Many2one('product.product', string='Cuenta de gasto', required=True, domain=[('sale_ok', '=', True)], readonly=True)
    producto_interes_id = fields.Many2one('product.product', string='Cuenta de interes', required=True, domain=[('sale_ok', '=', True)], readonly=True)
    account_id = fields.Many2one('account.account', 'Cuenta de desembolso', required=True, readonly=True)
    account_redes_id = fields.Many2one('account.account', 'Cuenta de redescuento', required=True, readonly=True)
    user_id = fields.Many2one('res.users', string='Responsable', index=True, readonly=True)
    invoice_count_cxc = fields.Integer(string='Factura Count', compute='_unavailable_balance', readonly=True)
    invoice_count_cxp = fields.Integer(string='Factura Count', compute='_unavailable_balance', readonly=True)
    payment_count = fields.Integer(string='Payment Count', compute='_unavailable_balance', readonly=True)
    cuotas_count = fields.Integer(string='cuotas Count', compute='_unavailable_balance', readonly=True)
    logs = fields.Text(readonly=True)

    def action_view_payment(self, *args, **kwargs):
        return self._legacy_blocked()

    def redescuento_cuenta(self, *args, **kwargs):
        return self._legacy_blocked()

    def fechainicio(self, *args, **kwargs):
        return self._legacy_blocked()

    def crear_factura_cxp(self, *args, **kwargs):
        return self._legacy_blocked()

    def activity_schedule(self, *args, **kwargs):
        return self._legacy_blocked()

    def crear_factura(self, *args, **kwargs):
        return self._legacy_blocked()

    def review_prestamo_2(self, *args, **kwargs):
        return self._legacy_blocked()

    def action_view_invoice_cxp(self, *args, **kwargs):
        return self._legacy_blocked()

    def back_draft(self, *args, **kwargs):
        return self._legacy_blocked()

    def validar(self, *args, **kwargs):
        return self._legacy_blocked()

    def review_prestamo(self, *args, **kwargs):
        return self._legacy_blocked()

    def generar_fechas_cuotas(self, *args, **kwargs):
        return self._legacy_blocked()

    def activity_feedback(self, *args, **kwargs):
        return self._legacy_blocked()

    def cancelar(self, *args, **kwargs):
        return self._legacy_blocked()

    def message_subscribe(self, *args, **kwargs):
        return self._legacy_blocked()

    def crear_factura_cxc(self, *args, **kwargs):
        return self._legacy_blocked()

    def message_post(self, *args, **kwargs):
        return self._legacy_blocked()

    def product_gasto(self, *args, **kwargs):
        return self._legacy_blocked()

    def comprobar_fecha(self, *args, **kwargs):
        return self._legacy_blocked()

    def re_write_cuotas(self, *args, **kwargs):
        return self._legacy_blocked()

    def product_interes(self, *args, **kwargs):
        return self._legacy_blocked()

    def action_view_invoice(self, *args, **kwargs):
        return self._legacy_blocked()

    def ending(self, *args, **kwargs):
        return self._legacy_blocked()

    def desembolso_cuenta(self, *args, **kwargs):
        return self._legacy_blocked()

    def re_validate(self, *args, **kwargs):
        return self._legacy_blocked()

    def message_unsubscribe(self, *args, **kwargs):
        return self._legacy_blocked()

    def onchangemes(self, *args, **kwargs):
        return self._legacy_blocked()

    def activity_unlink(self, *args, **kwargs):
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

    def _unavailable_balance(self):
        raise UserError('Indicador historico no conciliado; consulte los importes almacenados.')
