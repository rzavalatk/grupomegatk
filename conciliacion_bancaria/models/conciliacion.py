# -*- coding: utf-8 -*-
from math import isfinite
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConciliacionBancaria(models.Model):
    _name = 'conicliacion.bancaria'
    _inherit = ['mail.thread']
    _description = 'Conciliación Bancaria'
    _order = 'date desc'

    @api.onchange('account_id', 'company_id')
    def onchangemoneda(self):
        for rec in self:
            rec.currency_id = rec.account_id.currency_id or rec.company_id.currency_id

    @api.onchange('date')
    def onchangefecha(self):
        for rec in self:
            rec.mes_name = rec.date.strftime('%B') if rec.date else False

    company_id = fields.Many2one("res.company", "Compañia", required=True, tracking=True, default=lambda self: self.env.company)
    #('reconcile', '=', True),
    account_id = fields.Many2one("account.account", "Banco", tracking=True, required=True,)
    currency_id = fields.Many2one("res.currency", "Moneda", tracking=True)
    date = fields.Date(string="Fecha Final", help="Effective date for accounting entries", required=True, tracking=True)
    saldo_final = fields.Float(string='Saldo Final')
    name = fields.Text(string="Descripción", required=True, tracking=True)
    conciliacion_line = fields.One2many("conicliacion.bancaria.line", "conciliacion_id", "Detalle de conciliación")
    state = fields.Selection([('draft', 'Borrador'), ('validated', 'Validado'), ('anulated', "Anulado")], string="Estado", default='draft')
    difference = fields.Float(string='Diferencia', compute='_compute_rest_credit')
    mes_name = fields.Char("Mes del Año", tracking=True)
    saldo_inicial = fields.Float(string="Saldo Inicial")


    def _check_manager(self):
        if not self.env.user.has_group('conciliacion_bancaria.conciliacion_bancaria_manager'):
            raise AccessError(_('Solo el responsable puede operar conciliaciones bancarias.'))
        self.check_access('write')

    def _check_draft(self):
        if any(rec.state != 'draft' for rec in self):
            raise UserError(_('La conciliación debe estar en borrador.'))

    @api.constrains('account_id', 'company_id', 'currency_id')
    def _validate_header(self):
        for rec in self:
            if rec.company_id not in rec.env.companies or rec.company_id not in rec.account_id.company_ids:
                raise ValidationError(_('La cuenta debe pertenecer a la empresa autorizada.'))
            if rec.currency_id and rec.currency_id != (rec.account_id.currency_id or rec.company_id.currency_id):
                raise ValidationError(_('La moneda debe coincidir con la cuenta bancaria.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group('conciliacion_bancaria.conciliacion_bancaria_manager'):
            raise AccessError(_('Solo el responsable puede crear conciliaciones.'))
        prepared = []
        for values in vals_list:
            vals = dict(values)
            if vals.get('state', 'draft') != 'draft':
                raise ValidationError(_('La conciliación nueva debe estar en borrador.'))
            company = self.env['res.company'].browse(vals.get('company_id') or self.env.company.id)
            account = self.env['account.account'].browse(vals.get('account_id'))
            vals.setdefault('company_id', company.id)
            vals.setdefault('currency_id', (account.currency_id or company.currency_id).id)
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        if 'state' in vals:
            raise ValidationError(_('Use las acciones de la conciliación para cambiar el estado.'))
        if {'company_id','account_id','currency_id','date','saldo_inicial','saldo_final','conciliacion_line','name','mes_name'} & vals.keys():
            self._check_manager()
            self._check_draft()
        return super().write(vals)

    def unlink(self):
        self._check_manager()
        self._check_draft()
        return super().unlink()

    @api.depends('conciliacion_line.debe', 'conciliacion_line.haber',
                 'conciliacion_line.es_conciliado', 'conciliacion_line.importe_moneda',
                 'saldo_final', 'saldo_inicial', 'account_id.account_type', 'currency_id', 'company_id.currency_id')
    def _compute_rest_credit(self):
        for rec in self:
            selected = rec.conciliacion_line.filtered('es_conciliado')
            if rec.currency_id and rec.currency_id != rec.company_id.currency_id:
                net = sum(selected.mapped('importe_moneda'))
            else:
                net = sum(selected.mapped('debe')) - sum(selected.mapped('haber'))
            if rec.account_id.account_type == 'liability_credit_card':
                rec.difference = rec.saldo_inicial - net - rec.saldo_final
            else:
                rec.difference = rec.saldo_final - (rec.saldo_inicial + net)

    def _lock_header(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM conicliacion_bancaria WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        self.conciliacion_line.invalidate_recordset()

    def _line_domain(self):
        self.ensure_one()
        return [('company_id', '=', self.company_id.id), ('account_id', '=', self.account_id.id),
                ('date', '<=', self.date), ('move_id.state', '=', 'posted')]

    def _selected_lines(self):
        self.ensure_one()
        details = self.conciliacion_line.filtered('es_conciliado')
        entries = details.move_line_id
        if not details or len(entries) != len(details):
            raise ValidationError(_('Seleccione movimientos únicos y válidos.'))
        entries.check_access('write')
        entries.flush_recordset()
        self.env.cr.execute('SELECT id FROM account_move_line WHERE id IN %s ORDER BY id FOR UPDATE',
                            [tuple(entries.ids)])
        entries.invalidate_recordset()
        entries.move_id.invalidate_recordset()
        if entries - entries.filtered_domain(self._line_domain()):
            raise ValidationError(_('Hay movimientos no contabilizados, de otra empresa/cuenta o fuera de fecha.'))
        for detail in details:
            line = detail.move_line_id
            if line.move_id != detail.move_id or line.currency_id != detail.currency_id:
                raise ValidationError(_('El detalle no coincide con el asiento original.'))
            base = self.company_id.currency_id
            if base.compare_amounts(line.debit, detail.debe) or base.compare_amounts(line.credit, detail.haber):
                raise ValidationError(_('El importe del movimiento cambió; actualice el borrador.'))
            if line.currency_id.compare_amounts(line.amount_currency, detail.importe_moneda):
                raise ValidationError(_('El importe en moneda del movimiento cambió.'))
            if self.currency_id != self.company_id.currency_id and line.currency_id != self.currency_id:
                raise ValidationError(_('El movimiento no está expresado en la moneda de la cuenta.'))
        return details, entries

    def action_validate(self):
        self.ensure_one()
        self._check_manager()
        self._lock_header()
        if self.state == 'validated':
            return True
        self._check_draft()
        self._validate_header()
        details, entries = self._selected_lines()
        if any(line.es_conciliado or line.bank_statement_conciliation_id for line in entries):
            raise ValidationError(_('Un movimiento ya pertenece a otra conciliación.'))
        currency = self.currency_id or self.company_id.currency_id
        if not isfinite(self.difference) or not currency.is_zero(self.difference):
            raise UserError(_('Existe diferencia en la conciliación; revise los movimientos.'))
        with self.env.cr.savepoint():
            entries.write({'es_conciliado': True, 'bank_statement_conciliation_id': self.id})
            entries.move_id._sync_statement_conciliation()
            super(ConciliacionBancaria, self).write({'state': 'validated'})
        return True

    def validar(self):
        self.ensure_one()
        return any(not d.move_id or d.move_id.state != 'posted'
                   for d in self.conciliacion_line.filtered('es_conciliado'))

    def quitar_null(self):
        self._check_manager()
        self._check_draft()
        self.conciliacion_line.filtered(lambda d: not d.move_id or d.move_id.state != 'posted').unlink()

    def action_anulated(self):
        self.ensure_one()
        self._check_manager()
        self._lock_header()
        if self.state == 'anulated':
            return True
        if self.state != 'validated':
            raise UserError(_('Solo se puede anular una conciliación validada.'))
        details, entries = self._selected_lines()
        for line in entries:
            owner = line.bank_statement_conciliation_id
            if not owner and line.es_conciliado and line.move_id.conciliacion_id == self:
                # Legacy statement linkage is accepted only when unambiguous.
                other = self.env['conicliacion.bancaria.line'].search_count([
                    ('move_line_id', '=', line.id), ('es_conciliado', '=', True),
                    ('conciliacion_id.state', '=', 'validated'), ('conciliacion_id', '!=', self.id)])
                if other:
                    raise ValidationError(_('El historial de este movimiento requiere revisión manual.'))
            elif owner != self:
                raise ValidationError(_('El movimiento no pertenece a esta conciliación.'))
        with self.env.cr.savepoint():
            entries.write({'es_conciliado': False, 'bank_statement_conciliation_id': False})
            entries.move_id._sync_statement_conciliation()
            super(ConciliacionBancaria, self).write({'state': 'anulated'})
        return True

    def back_draft(self):
        self.ensure_one()
        self._check_manager()
        self._lock_header()
        if self.state != 'anulated':
            raise UserError(_('Solo una conciliación anulada puede volver a borrador.'))
        return super(ConciliacionBancaria, self).write({'state': 'draft'})

    def _values_from_move_line(self, line):
        self.ensure_one()
        return {'conciliacion_id': self.id, 'move_id': line.move_id.id, 'move_line_id': line.id,
                'partner_id': line.partner_id.id, 'date': line.date, 'currency_id': line.currency_id.id,
                'es_conciliado': False, 'name': line.ref or line.name,
                'importe_moneda': line.amount_currency, 'debe': line.debit, 'haber': line.credit}

    def get_movimientos(self):
        self.ensure_one()
        self._check_manager()
        self._check_draft()
        self._validate_header()
        prior = self.search([('state', '=', 'validated'), ('company_id', '=', self.company_id.id),
                             ('account_id', '=', self.account_id.id), ('currency_id', '=', self.currency_id.id),
                             ('date', '<', self.date)], order='date desc, id desc', limit=1)
        if prior:
            self.saldo_inicial = prior.saldo_final
        self.quitar_null()
        entries = self.env['account.move.line'].search(self._line_domain() + [
            ('es_conciliado', '=', False), ('bank_statement_conciliation_id', '=', False)])
        existing = self.conciliacion_line.move_line_id
        if entries - existing:
            self.env['conicliacion.bancaria.line'].create([
                self._values_from_move_line(line) for line in entries - existing])
        return True


class Debitline(models.Model):
    _name = 'conicliacion.bancaria.line'
    _description = "LIneas de la descripción bancaria"

    conciliacion_id = fields.Many2one('conicliacion.bancaria', 'Conciliación')
    move_id = fields.Many2one("account.move", "Movimiento")
    move_line_id = fields.Many2one("account.move.line", "Linea de movimiento")
    partner_id = fields.Many2one('res.partner', 'Empresa')
    date = fields.Date(string="Fecha", help="Effective date for accounting entries", required=True)
    name = fields.Char('Descripción')
    debe = fields.Float('Debe')
    haber = fields.Float("Haber")
    currency_id = fields.Many2one('res.currency', string='Currency')
    analytic_id = fields.Many2one("account.analytic.account", string="Cuenta Analitica")
    es_conciliado = fields.Boolean("Conciliado")
    importe_moneda = fields.Float("Importe de moneda")
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            parent = self.env['conicliacion.bancaria'].browse(vals.get('conciliacion_id')).exists()
            if not parent:
                raise ValidationError(_('El detalle requiere una conciliación.'))
            parent.check_access('read')
            parent._check_draft()
        return super().create(vals_list)

    def write(self, vals):
        parents = self.conciliacion_id
        if 'conciliacion_id' in vals:
            if not vals['conciliacion_id']:
                raise ValidationError(_('El detalle debe pertenecer a una conciliación.'))
            parents |= self.env['conicliacion.bancaria'].browse(vals['conciliacion_id'])
        parents.check_access('read')
        parents._check_draft()
        return super().write(vals)

    def unlink(self):
        self.conciliacion_id.check_access('read')
        self.conciliacion_id._check_draft()
        return super().unlink()

    @api.constrains('conciliacion_id', 'move_line_id', 'move_id')
    def _validate_line_scope(self):
        for detail in self:
            parent = detail.conciliacion_id
            aml = detail.move_line_id
            if not parent or not aml or aml.move_id != detail.move_id:
                raise ValidationError(_('El detalle requiere un movimiento contable válido.'))
            aml.check_access('read')
            if not aml.filtered_domain(parent._line_domain()):
                raise ValidationError(_('Movimiento de otra empresa/cuenta o fuera de fecha.'))
