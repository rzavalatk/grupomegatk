# -*- coding: utf-8 -*-
from math import isfinite
from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class LiquidacionGastos(models.Model):
    _name = 'gastos.megatk'
    _inherit = ['mail.thread','mail.activity.mixin']
    _order = 'create_date desc'
    _description = 'Gastos de personal'

    @api.onchange('empleado_solicitud')
    def onchangeempleado(self):
        for rec in self:
            rec.cuenta_anticipo_id = rec.empleado_solicitud.account_id

    @api.depends('detalle_gastos_ids.monto', 'detalle_gastos_ids.monto_comprobante', 'monto_anticipo')
    def get_totalgastos(self):
        for rec in self:
            rec.total_solicitado = sum(rec.detalle_gastos_ids.mapped('monto'))
            rec.total_gastos = sum(rec.detalle_gastos_ids.mapped('monto_comprobante'))
            rec.total_diferencia = rec.total_gastos - rec.monto_anticipo
            rec.activar_cuenta_cxc = rec.total_diferencia < 0
            rec.activar_caja = rec.total_diferencia > 0
            rec.activar_cuenta_gasto = True

    company_id = fields.Many2one("res.company", "Empresa", required=True, default=lambda self: self.env.company,)
    name = fields.Char("Motivo", required=True, tracking=True)
    fecha_inicio = fields.Date("Fecha de inicio", required=True, tracking=True)
    fecha_final = fields.Date("Fecha final", required=True, tracking=True)
    fecha_aprobacion = fields.Date("Fecha de Aprobación", readonly=True, tracking=True)
    empleado_solicitud = fields.Many2one("res.partner", string="Solicitante", required=True, tracking=True)
    #line_ids = fields.One2many("stock.requisition.line", "obj_parent", "Lineas")
    state = fields.Selection( [('draft', 'Borrador'),  ('pendiente', 'Pendiente de aprobacíón'), ('aprobado', 'Aprobado'), ('desembolso', 'Desembolsado'),
        ('liquidado', 'Liquidado'), ('rechazado', 'Rechazado')], string="Estado", default='draft')
    tipo_gasto = fields.Selection([('viatico', 'Viatico'), ('otro', 'Otros')], string="Tipo de gasto", required=True)

    #relacion de unos a muchos
    detalle_gastos_ids = fields.One2many("gastos.lineas.megatk", "obj_parent", "Detalle de gastos")
    comentarios = fields.Text("Comentarios")
    total_solicitado = fields.Float("Monto solicitado", compute=get_totalgastos, tracking=True)
    total_gastos = fields.Float("Total gastos", compute=get_totalgastos, tracking=True)
    total_diferencia = fields.Float("Diferencia", compute=get_totalgastos, tracking=True)
    monto_anticipo = fields.Float("Monto de anticipo", tracking=True)
    banco_id = fields.Many2one("banks.check", "Cheque/Transferencia", tracking=True, copy=False)
    banco_debit_id = fields.Many2one("banks.debit", "Debito", tracking=True, copy=False)
    journal_id = fields.Many2one("account.journal", "Diario", domain=[('type','=','general')])
    move_id = fields.Many2one('account.move', 'Apunte Contable', readonly=True, copy=False)

    activar_cuenta_gasto = fields.Boolean("Activar", compute=get_totalgastos)
    activar_cuenta_cxc = fields.Boolean("Activar", compute=get_totalgastos)
    activar_caja = fields.Boolean("Activar", compute=get_totalgastos)
    analytic_id = fields.Many2one("account.analytic.account", string="Cuenta Analitica", domain="[('company_id', '=', company_id)]")

    cuenta_anticipo_id = fields.Many2one("account.account", "Cuenta de anticipos", required=True)
    cuenta_gasto_id = fields.Many2one("account.account", "Cuenta de gastos")
    cuenta_cxc_id = fields.Many2one("account.account", "Cuenta por cobrar")
    cuenta_caja_id = fields.Many2one("account.account", "Cuenta de caja/bancos")
    fecha_liquidacion = fields.Date("Fecha de liquidación")
    cotizaciones_ids = fields.Many2many(comodel_name="sale.order",relation="gastos_sale_order",column1="gastos_ids",column2="sale_order_ids",string="Cotización")

    def _check_manager(self, role=None):
        if not self.env.user.has_group('gastos_megatk.grupo_gastos_personal_manager'):
            raise AccessError(_('No tiene permiso para operar gastos de personal.'))
        if role and not self.env.user.has_group('gastos_megatk.grupo_gastos_personal_' + role):
            raise AccessError(_('No tiene permiso para realizar esta transición.'))
        self.check_access('write')

    def _lock_expense(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM gastos_megatk WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        self.detalle_gastos_ids.invalidate_recordset()

    def _require_state(self, states):
        if any(rec.state not in states for rec in self):
            raise UserError(_('La solicitud no se encuentra en el estado requerido.'))

    @api.constrains('company_id','empleado_solicitud','cuenta_anticipo_id','fecha_inicio','fecha_final')
    def _check_scope(self):
        for rec in self:
            if rec.company_id not in rec.env.companies:
                raise AccessError(_('La solicitud pertenece a otra empresa.'))
            if rec.empleado_solicitud.company_id and rec.empleado_solicitud.company_id != rec.company_id:
                raise ValidationError(_('El solicitante pertenece a otra empresa.'))
            if rec.company_id not in rec.cuenta_anticipo_id.company_ids:
                raise ValidationError(_('La cuenta de anticipos pertenece a otra empresa.'))
            if rec.fecha_final < rec.fecha_inicio:
                raise ValidationError(_('La fecha final debe ser mayor o igual a la inicial.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group('gastos_megatk.grupo_gastos_personal_manager'):
            raise AccessError(_('No puede crear solicitudes de gastos.'))
        for vals in vals_list:
            if vals.get('state','draft') != 'draft' or any(vals.get(f) for f in ('move_id','banco_id','banco_debit_id')):
                raise ValidationError(_('La solicitud nueva debe estar en borrador, sin desembolso ni asiento.'))
        return super().create(vals_list)

    def write(self, vals):
        guarded = {'state','move_id','banco_id','banco_debit_id','fecha_aprobacion'}
        if guarded & vals.keys():
            raise ValidationError(_('Use las acciones autorizadas para cambiar el estado o movimientos.'))
        self._check_manager()
        if {'company_id','empleado_solicitud','cuenta_anticipo_id','fecha_inicio','fecha_final','tipo_gasto','monto_anticipo'} & vals.keys():
            self._require_state(('draft','pendiente','aprobado'))
        if {'journal_id','cuenta_gasto_id','cuenta_cxc_id','cuenta_caja_id','fecha_liquidacion','analytic_id','detalle_gastos_ids','name','cotizaciones_ids'} & vals.keys():
            self._require_state(('draft','pendiente','aprobado','desembolso'))
        return super().write(vals)

    def _transition(self, values):
        # Internal call after role/state checks. Never an RPC state setter.
        return super(LiquidacionGastos, self).write(values)

    def solicitar_aprobacion(self):
        self.ensure_one()
        self._check_manager()
        self._lock_expense()
        self._require_state(('draft',))
        self._check_scope()
        if not self.detalle_gastos_ids or self.total_solicitado <= 0:
            raise UserError(_('Ingrese un detalle de gastos positivo.'))
        if any(not isfinite(line.monto) or line.monto <= 0 for line in self.detalle_gastos_ids):
            raise ValidationError(_('Revise todos los importes solicitados.'))
        return self._transition({'state':'pendiente'})

    def aprobar_gastos(self):
        self._check_manager('aprobar')
        self._lock_expense()
        self._require_state(('pendiente',))
        return self._transition({'state':'aprobado','fecha_aprobacion':fields.Date.context_today(self)})

    def rechazar_gastos(self):
        self._check_manager('rechazar')
        self._lock_expense()
        self._require_state(('pendiente',))
        return self._transition({'state':'rechazado'})

    def rechazar_gastos_admin(self):
        return self.rechazar_gastos()

    def back_draft(self):
        self._check_manager()
        self._lock_expense()
        self._require_state(('pendiente','rechazado'))
        return self._transition({'state':'draft'})

    def _register_disbursement(self, document, amount_base):
        self.ensure_one()
        self._check_manager('desembolso')
        self._require_state(('aprobado',))
        if self.banco_id or self.banco_debit_id:
            raise ValidationError(_('La solicitud ya tiene un documento de desembolso.'))
        if (document.company_id != self.company_id or document.state != 'validated'
                or not document.move_id or document.move_id.company_id != self.company_id):
            raise ValidationError(_('El documento bancario debe ser válido y de la misma empresa.'))
        if amount_base <= 0 or not isfinite(amount_base):
            raise ValidationError(_('El anticipo debe ser positivo.'))
        self.detalle_gastos_ids._set_parent_flag(True)
        values = {'state':'desembolso','monto_anticipo':amount_base}
        values['banco_id' if document._name == 'banks.check' else 'banco_debit_id'] = document.id
        return self._transition(values)

    def desembolsar_gasto(self):
        # Compatibility action for legacy approved records with a linked document.
        self._check_manager('desembolso')
        self._lock_expense()
        self._require_state(('aprobado',))
        if bool(self.banco_id) == bool(self.banco_debit_id):
            raise UserError(_('Seleccione exactamente un documento bancario válido.'))
        doc = self.banco_id or self.banco_debit_id
        if doc.company_id != self.company_id or doc.state != 'validated' or not doc.move_id:
            raise ValidationError(_('El documento bancario no es válido.'))
        amount = self.company_id.currency_id.round(doc.total * doc.currency_rate)
        self.detalle_gastos_ids._set_parent_flag(True)
        return self._transition({'state':'desembolso','monto_anticipo':amount})

    def _check_account(self, account):
        if not account or self.company_id not in account.company_ids or not account.active:
            raise ValidationError(_('Configure las cuentas activas de la empresa.'))

    def liquidar_gastos(self):
        self.ensure_one()
        self._check_manager('liquidar')
        self._lock_expense()
        if self.state == 'liquidado' and self.move_id:
            return self.move_id.id
        self._require_state(('desembolso',))
        self._check_scope()
        if bool(self.banco_id) == bool(self.banco_debit_id):
            raise ValidationError(_('El anticipo debe tener un único documento bancario.'))
        if not self.fecha_liquidacion or not self.journal_id or self.journal_id.company_id != self.company_id:
            raise UserError(_('Configure fecha y diario de liquidación de la misma empresa.'))
        if self.journal_id.type != 'general':
            raise ValidationError(_('Seleccione un diario general para liquidar gastos.'))
        if self.move_id:
            raise ValidationError(_('Ya existe un asiento de liquidación.'))
        if any(not isfinite(d.monto_comprobante) or d.monto_comprobante < 0 for d in self.detalle_gastos_ids):
            raise ValidationError(_('Revise los importes de los comprobantes.'))
        company = self.company_id
        currency = company.currency_id
        advance = currency.round(self.monto_anticipo)
        total = currency.round(self.total_gastos)
        if not isfinite(advance) or advance <= 0 or not isfinite(total) or total < 0:
            raise ValidationError(_('Revise el anticipo y los gastos reales.'))
        self._check_account(self.cuenta_anticipo_id)
        self._check_account(self.cuenta_gasto_id)
        if self.analytic_id and self.analytic_id.company_id and self.analytic_id.company_id != company:
            raise ValidationError(_('La cuenta analítica pertenece a otra empresa.'))
        def entry(account, debit, credit, analytic=False):
            payload = {'name':self.name,'account_id':account.id,'partner_id':self.empleado_solicitud.id,
                       'debit':debit,'credit':credit}
            if analytic and self.analytic_id:
                payload['analytic_distribution'] = {str(self.analytic_id.id):100.0}
            return Command.create(payload)
        diff = currency.round(total-advance)
        values=[entry(self.cuenta_anticipo_id,0,advance),entry(self.cuenta_gasto_id,total,0,True)]
        if diff < 0:
            self._check_account(self.cuenta_cxc_id)
            values.append(entry(self.cuenta_cxc_id,-diff,0))
        elif diff > 0:
            self._check_account(self.cuenta_caja_id)
            values.append(entry(self.cuenta_caja_id,0,diff))
        with self.env.cr.savepoint():
            # Existing workflow leaves this entry unposted for accounting review.
            move = self.env['account.move'].with_company(company).create({
                'move_type':'entry','company_id':company.id,'journal_id':self.journal_id.id,
                'date':self.fecha_liquidacion,'ref':self.name,'line_ids':values})
            self.detalle_gastos_ids._set_parent_flag(False)
            self._transition({'state':'liquidado','move_id':move.id})
        return move.id

    def cancelar_liquidados(self):
        self.ensure_one()
        self._check_manager('liquidar')
        self._lock_expense()
        self._require_state(('liquidado',))
        if not self.move_id or self.move_id.state != 'draft' or self.move_id.company_id != self.company_id:
            raise UserError(_('No se puede eliminar un asiento contabilizado; revise el procedimiento de reversión.'))
        with self.env.cr.savepoint():
            move = self.move_id
            self._transition({'state':'desembolso','move_id':False})
            move.unlink()
            self.detalle_gastos_ids._set_parent_flag(True)
        return True

    def unlink(self):
        self._check_manager()
        self._require_state(('draft','rechazado'))
        return super().unlink()


class LineaGastos(models.Model):
    _name = "gastos.lineas.megatk"
    _description = "description"

    obj_parent = fields.Many2one("gastos.megatk", "Gasto")
    gasto_id = fields.Many2one("gastos.megatk.conceptos", "Tipo de gasto")
    name = fields.Char("Descripción")
    monto = fields.Float("Monto solicitado", required=True)
    comprobante = fields.Char("Factura/Comprobante")
    monto_comprobante = fields.Float("Monto a liquidar")
    estado_parent = fields.Boolean("Flag")

    def _set_parent_flag(self, flag):
        return super(LineaGastos, self).write({'estado_parent':flag})

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            parent = self.env['gastos.megatk'].browse(vals.get('obj_parent')).exists()
            if not parent or vals.get('estado_parent'):
                raise ValidationError(_('El detalle debe pertenecer a una solicitud en borrador.'))
            parent.check_access('read')
            parent._require_state(('draft',))
        return super().create(vals_list)

    def write(self, vals):
        parents = self.obj_parent
        parents.check_access('read')
        if 'estado_parent' in vals or 'obj_parent' in vals:
            raise ValidationError(_('No puede cambiar la solicitud ni el estado del detalle.'))
        if set(vals) & {'monto','gasto_id','name'}:
            parents._require_state(('draft',))
        if set(vals) & {'monto_comprobante','comprobante'}:
            parents._require_state(('desembolso',))
        return super().write(vals)

    def unlink(self):
        self.obj_parent.check_access('read')
        self.obj_parent._require_state(('draft','rechazado'))
        return super().unlink()
