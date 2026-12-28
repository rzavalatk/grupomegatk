from odoo import api, fields, models
from odoo.exceptions import UserError

class Afiliados(models.Model):
    _name = 'prestamos.afiliados'
    _rec_name = 'name_mostrar'
    _description = 'Prestamos Afiliados'
    _order = 'name_mostrar desc'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    name_mostrar = fields.Char('Nombre', copy=False, readonly=True)
    res_partner_prov_id = fields.Many2one('res.partner', string='Afiliado', readonly=True)
    cuenta = fields.Char('Numero de cuenta', copy=False, readonly=True)
    currency_id = fields.Many2one('res.currency', 'Moneda', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, readonly=True)
    state = fields.Selection([('draft', 'Borrador'), ('cancelado', 'Cancelado'), ('validado', 'Validado')], string='Estado', copy=False, readonly=True)
    active = fields.Boolean(string='Activo', readonly=True)
    movimientos_line = fields.One2many('prestamos.afiliados.movimientos', 'moviminetos_id', 'Detalle de moviminetos', readonly=True)
    saldo_inicial = fields.Float(string='Ultimo depósito', copy=False, readonly=True)
    saldo_real = fields.Float(string='Saldo real', copy=False, compute='_unavailable_balance', readonly=True)
    fecha_apertura = fields.Date(string='Fecha de apertura', required=True, readonly=True)
    user_id = fields.Many2one('res.users', string='Responsable', index=True, readonly=True)
    invoice_cxc_ids = fields.Many2many('account.move', string='Facturas cxc', copy=False, readonly=True)
    invoice_count_cxp = fields.Integer(string='Factura Count', compute='_unavailable_balance', readonly=True)
    payment_ids = fields.Many2many('account.payment', string='Pagos', copy=False, readonly=True)
    pagos_id = fields.Many2one('account.account', 'Recibir depósito', required=True, copy=True, readonly=True)

    def back_draft(self, *args, **kwargs):
        return self._legacy_blocked()

    def message_subscribe(self, *args, **kwargs):
        return self._legacy_blocked()

    def onchangeafiliado(self, *args, **kwargs):
        return self._legacy_blocked()

    def activity_schedule(self, *args, **kwargs):
        return self._legacy_blocked()

    def message_post(self, *args, **kwargs):
        return self._legacy_blocked()

    def activity_unlink(self, *args, **kwargs):
        return self._legacy_blocked()

    def actualizar(self, *args, **kwargs):
        return self._legacy_blocked()

    def message_unsubscribe(self, *args, **kwargs):
        return self._legacy_blocked()

    def activity_feedback(self, *args, **kwargs):
        return self._legacy_blocked()

    def cancelar(self, *args, **kwargs):
        return self._legacy_blocked()

    def action_view_invoice_cxp(self, *args, **kwargs):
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

class AfiliadosMovimientos(models.Model):
    _name = 'prestamos.afiliados.movimientos'
    _description = 'Prestamos Afiliados Movimientos'
    _order = 'date desc'
    moviminetos_id = fields.Many2one('prestamos.afiliados', 'Conciliación', readonly=True)
    move_id = fields.Many2one('account.move', 'Movimiento', readonly=True)
    move_line_id = fields.Many2one('account.move.line', 'Linea de movimiento', readonly=True)
    partner_id = fields.Many2one('res.partner', 'Empresa', readonly=True)
    date = fields.Date(string='Fecha', help='Effective date for accounting entries', required=True, readonly=True)
    name = fields.Char('Descripción', readonly=True)
    debe = fields.Float('Debe', readonly=True)
    haber = fields.Float('Haber', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)
    analytic_id = fields.Many2one('account.analytic.account', string='Cuenta Analitica', readonly=True)
    importe_moneda = fields.Float('Importe de moneda', readonly=True)
    impreso = fields.Boolean('Impreso', readonly=True)

    def onchangeafiliado(self, *args, **kwargs):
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
