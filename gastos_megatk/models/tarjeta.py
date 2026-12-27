# -*- coding: utf-8 -*-
from math import isfinite
from odoo import api, Command, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class LiquidacionTarjetas(models.Model):
    _name = 'gastos.tarjeta.megatk'
    _inherit = ['mail.thread','mail.activity.mixin']
    _order = 'create_date desc'
    _description = 'Compras con tarjeta'

    @api.onchange('currency_id','fecha_inicio','company_id')
    def onchangecurrency(self):
        for rec in self:
            if rec.currency_id and rec.company_id:
                rec.es_moneda_base = rec.currency_id == rec.company_id.currency_id
                rec.currency_rate = rec.currency_id._convert(1,rec.company_id.currency_id,rec.company_id,
                    rec.fecha_inicio or fields.Date.context_today(rec),round=False)

    @api.onchange('detalle_gastos_ids')
    def _onchange_detalle_gastos_ids(self):
        for rec in self:
            rec.total_gastos = sum(rec.detalle_gastos_ids.mapped('monto'))

    company_id = fields.Many2one("res.company", "Empresa", required=True, default=lambda self: self.env.company)
    name = fields.Char("Motivo", required=True, tracking=True)
    fecha_inicio = fields.Date("Fecha de inicio", required=True, tracking=True)
    fecha_aprobacion = fields.Date("Fecha de Aprobación", readonly=True, tracking=True)
    empleado_solicitud = fields.Many2one("res.partner", "Solicitante", required=True, tracking=True)
    #line_ids = fields.One2many("stock.requisition.line", "obj_parent", "Lineas")
    state = fields.Selection( [('draft', 'Borrador'),  ('pendiente', 'Pendiente de aprobacíón'), 
        ('liquidado', 'Validado'), ('rechazado', 'Rechazado')], string="Estado", default='draft')

    #relacion de unos a muchos
    detalle_gastos_ids = fields.One2many("gastos.tarjeta.lineas.megatk", "obj_parent", "Detalle de gastos")
    comentarios = fields.Text("Comentarios")
    total_gastos = fields.Float("Total gastos", store=True, tracking=True)
    journal_id = fields.Many2one("account.journal", "Tarjeta", required=True, domain=[('type','=','bank')])
    debito_id = fields.Many2one('banks.debit', 'Apunte Contable', readonly=True)
    
    currency_id = fields.Many2one("res.currency", "Moneda", default=lambda self: self.env.company.currency_id, domain=[('active', '=', True)])
    cuenta_gasto_id = fields.Many2one("account.account", "Cuenta de gastos")
    fecha_liquidacion = fields.Date("Fecha de liquidación")

    es_moneda_base = fields.Boolean("Es moneda base")
    currency_rate = fields.Float("Tasa de Cambio", digits=(12, 6), default=1.0)
    cotizaciones_ids = fields.Many2many(comodel_name="sale.order",relation="gastos_tarjetas_sale_order",column1="tarjetas_ids",column2="sale_order_ids",string="Cotización")

    def _check_manager(self, role=None):
        if not self.env.user.has_group('gastos_megatk.grupo_gastos_tarjeta_manager'):
            raise AccessError(_('No tiene permiso para operar compras con tarjeta.'))
        if role and not self.env.user.has_group('gastos_megatk.grupo_gastos_personal_' + role):
            raise AccessError(_('No tiene permiso para realizar esta transición.'))
        self.check_access('write')

    def _lock_card(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM gastos_tarjeta_megatk WHERE id=%s FOR UPDATE',[self.id])
        self.invalidate_recordset()
        self.detalle_gastos_ids.invalidate_recordset()

    def _require_state(self, states):
        if any(rec.state not in states for rec in self):
            raise UserError(_('La compra no se encuentra en el estado requerido.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group('gastos_megatk.grupo_gastos_tarjeta_manager'):
            raise AccessError(_('No puede crear compras con tarjeta.'))
        for vals in vals_list:
            if vals.get('state','draft') != 'draft' or vals.get('debito_id'):
                raise ValidationError(_('La compra nueva debe estar en borrador, sin movimiento.'))
        return super().create(vals_list)

    def write(self, vals):
        self._check_manager()
        if {'state','debito_id','fecha_aprobacion'} & vals.keys():
            raise ValidationError(_('Use las acciones autorizadas para cambiar estado y movimiento.'))
        if set(vals) - {'comentarios','message_follower_ids','activity_ids'}:
            self._require_state(('draft','pendiente'))
        return super().write(vals)

    def _transition(self, vals):
        return super(LiquidacionTarjetas,self).write(vals)

    def _validate_scope(self):
        self.ensure_one()
        company=self.company_id
        if company not in self.env.companies or self.journal_id.company_id != company:
            raise ValidationError(_('La tarjeta y la compra deben pertenecer a la empresa autorizada.'))
        if self.empleado_solicitud.company_id and self.empleado_solicitud.company_id != company:
            raise ValidationError(_('El solicitante pertenece a otra empresa.'))
        if self.journal_id.type != 'bank' or self.currency_id != (self.journal_id.currency_id or company.currency_id):
            raise ValidationError(_('La tarjeta y la moneda deben coincidir.'))
        if not self.detalle_gastos_ids or any(not isfinite(d.monto) or d.monto <= 0 for d in self.detalle_gastos_ids):
            raise ValidationError(_('Ingrese importes de compra positivos.'))
        for d in self.detalle_gastos_ids:
            if not d.account_id or company not in d.account_id.company_ids or not d.account_id.active:
                raise ValidationError(_('Seleccione cuentas activas de la empresa.'))
            if d.partner_id.company_id and d.partner_id.company_id != company:
                raise ValidationError(_('El contacto pertenece a otra empresa.'))
            if d.analytic_id and d.analytic_id.company_id and d.analytic_id.company_id != company:
                raise ValidationError(_('La cuenta analítica pertenece a otra empresa.'))

    def solicitar_aprobacion(self):
        self._check_manager()
        self._lock_card()
        self._require_state(('draft',))
        self._validate_scope()
        return self._transition({'state':'pendiente','total_gastos':sum(self.detalle_gastos_ids.mapped('monto'))})

    def rechazar_gastos(self):
        self._check_manager('rechazar')
        self._lock_card()
        self._require_state(('pendiente',))
        return self._transition({'state':'rechazado'})

    def back_draft(self):
        self._check_manager()
        self._lock_card()
        self._require_state(('pendiente','rechazado'))
        return self._transition({'state':'draft'})

    def liquidar_gastos(self):
        self._check_manager('liquidar')
        self._lock_card()
        if self.state == 'liquidado' and self.debito_id:
            return self.debito_id.id
        self._require_state(('pendiente',))
        self._validate_scope()
        currency = self.currency_id
        rate = self.currency_rate
        if not isfinite(rate) or rate <= 0 or (currency == self.company_id.currency_id and rate != 1):
            raise ValidationError(_('Tasa de cambio inválida.'))
        if self.debito_id:
            raise ValidationError(_('La compra ya tiene movimiento.'))
        total = currency.round(sum(self.detalle_gastos_ids.mapped('monto')))
        lines = [Command.create({'account_id':d.account_id.id,'analytic_id':d.analytic_id.id,
            'move_type':'debit','name':d.name,'amount':d.monto,
            'partner_id':d.partner_id.id}) for d in self.detalle_gastos_ids]
        with self.env.cr.savepoint():
            doc = self.env['banks.debit'].with_company(self.company_id).create({
                'company_id':self.company_id.id,'journal_id':self.journal_id.id,
                'date':self.fecha_inicio,'total':total,'name':self.name,
                'es_moneda_base':currency == self.company_id.currency_id,
                'currency_rate':rate,'currency_id':currency.id,'doc_type':'debit','debit_line':lines})
            doc.action_validate()
            if doc.state != 'validated' or not doc.move_id:
                raise ValidationError(_('El débito bancario no generó su asiento.'))
            self._transition({'state':'liquidado','debito_id':doc.id,'total_gastos':total,
                'fecha_liquidacion':self.fecha_liquidacion or fields.Date.context_today(self),
                'fecha_aprobacion':fields.Date.context_today(self)})
        return doc.id

    def unlink(self):
        self._check_manager()
        self._require_state(('draft','rechazado'))
        return super().unlink()


class LineaGastos(models.Model):
    _name = "gastos.tarjeta.lineas.megatk"
    _description = "description"

    obj_parent = fields.Many2one("gastos.tarjeta.megatk", "Gasto")
    name = fields.Char("Descripción")
    comprobante = fields.Char("Factura/Comprobante")
    account_id = fields.Many2one('account.account', 'Cuenta', domain="[('active', '=', True)]")
    analytic_id = fields.Many2one("account.analytic.account", string="Cuenta Analitica", domain="['|', ('company_id', '=', False), ('company_id', 'in', allowed_company_ids)]")
    partner_id = fields.Many2one('res.partner', 'Empresa o Persona')
    monto = fields.Float("Monto a liquidar")
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            parent=self.env['gastos.tarjeta.megatk'].browse(vals.get('obj_parent')).exists()
            if not parent:
                raise ValidationError(_('El detalle requiere una compra.'))
            parent.check_access('read')
            parent._require_state(('draft',))
        return super().create(vals_list)

    def write(self, vals):
        if 'obj_parent' in vals:
            raise ValidationError(_('No puede trasladar detalles de compra.'))
        self.obj_parent.check_access('read')
        self.obj_parent._require_state(('draft',))
        return super().write(vals)

    def unlink(self):
        self.obj_parent.check_access('read')
        self.obj_parent._require_state(('draft','rechazado'))
        return super().unlink()
