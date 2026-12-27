# -*- coding: utf-8 -*-
from math import isfinite
from odoo import api, Command, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class Wizardgenerarmovimiento(models.TransientModel):
    _name = 'conciliacion.wizard.movimientos'
    _description = 'Generar Movimientos'

    def _get_statement(self):
        if self.env.context.get('active_model') != 'conicliacion.bancaria':
            return self.env['conicliacion.bancaria']
        return self.env['conicliacion.bancaria'].browse(self.env.context.get('active_id')).exists()

    def _get_company(self):
        return self._get_statement().company_id

    def _get_account(self):
        return self._get_statement().account_id

    @api.depends('wizard_ids.amount', 'wizard_ids.move_type', 'monto', 'doc_type')
    def _compute_rest_credit(self):
        for rec in self:
            debit = sum(rec.wizard_ids.filtered(lambda line: line.move_type == 'debit').mapped('amount'))
            credit = sum(rec.wizard_ids.filtered(lambda line: line.move_type == 'credit').mapped('amount'))
            rec.total_debitos, rec.total_creditos = debit, credit
            rec.rest_credit = rec.monto - (debit - credit if rec.doc_type == 'debit' else credit - debit)

    total_debitos = fields.Float("Total débitos", compute=_compute_rest_credit)
    total_creditos = fields.Float("Total créditos", compute=_compute_rest_credit)
    rest_credit = fields.Float('Diferencia', compute=_compute_rest_credit)

    company_id = fields.Many2one("res.company", "Empresa", default=_get_company, required=True)
    name = fields.Char("Descripción", required=True)
    journal_id = fields.Many2one("account.journal", "Diario", required=True)
    fecha = fields.Date("Fecha", required=True)
    monto = fields.Float("Monto")
    account_id = fields.Many2one('account.account', 'Cuenta', required=True, default=_get_account)
    doc_type = fields.Selection([('debit', 'Débito'), ('credit','Crédito')], string='Tipo', required=True)
    wizard_ids = fields.One2many("conciliacion.wizard.movimientos.line", "wizard_id", "Movimientos")
    currency_id = fields.Many2one("res.currency", "Moneda", domain=[('active', '=', True)])
    currency_rate = fields.Float("Tasa de Cambio", digits=(12, 6))
    es_moneda_base = fields.Boolean("Es moneda base")

    statement_id = fields.Many2one('conicliacion.bancaria', readonly=True, default=_get_statement)
    move_id = fields.Many2one('account.move', readonly=True, copy=False)

    @api.onchange('journal_id', 'company_id')
    def onchangejournal(self):
        for rec in self:
            if rec.journal_id:
                rec.currency_id = rec.journal_id.currency_id or rec.company_id.currency_id
                rec.onchangecurrency()

    @api.onchange('currency_id', 'fecha', 'company_id')
    def onchangecurrency(self):
        for rec in self:
            if rec.currency_id and rec.company_id:
                rec.es_moneda_base = rec.currency_id == rec.company_id.currency_id
                rec.currency_rate = rec.currency_id._convert(1, rec.company_id.currency_id,
                    rec.company_id, rec.fecha or fields.Date.context_today(rec), round=False)

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('move_id') for vals in vals_list):
            raise ValidationError(_('El asistente nuevo no puede tener asiento registrado.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'move_id' in vals or any(rec.move_id for rec in self):
            raise ValidationError(_('El asiento del asistente se asigna únicamente al registrar.'))
        return super().write(vals)

    def action_validate(self):
        return self.generate_asiento()

    def generate_asiento(self):
        self.ensure_one()
        self.check_access('write')
        statement = self.statement_id
        if not statement:
            raise ValidationError(_('Abra el asistente desde la conciliación bancaria.'))
        statement._check_manager()
        statement._lock_header()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM conciliacion_wizard_movimientos WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        if self.move_id:
            return {'type': 'ir.actions.act_window_close'}
        statement._check_draft()
        statement._validate_header()
        company = self.company_id
        currency = self.currency_id or company.currency_id
        if company != statement.company_id or self.account_id != statement.account_id or self.journal_id.company_id != company:
            raise ValidationError(_('La empresa, diario y cuenta deben corresponder a la conciliación.'))
        if currency != statement.currency_id or currency != (self.journal_id.currency_id or company.currency_id):
            raise ValidationError(_('La moneda debe coincidir con la conciliación y diario.'))
        if self.fecha > statement.date:
            raise ValidationError(_('El movimiento debe estar dentro del corte de conciliación.'))
        rate = self.currency_rate
        if not isfinite(rate) or rate <= 0 or (currency == company.currency_id and rate != 1):
            raise ValidationError(_('Tasa de cambio inválida.'))
        if not isfinite(self.monto) or currency.compare_amounts(self.monto, 0) <= 0:
            raise UserError(_('El total debe ser mayor que cero.'))
        if not self.wizard_ids or any(not isfinite(d.amount) or currency.compare_amounts(d.amount, 0) <= 0 for d in self.wizard_ids):
            raise UserError(_('Ingrese detalles con importes positivos.'))
        if not currency.is_zero(self.rest_credit):
            raise UserError(_('Existen diferencias entre el detalle y total de la transacción.'))
        vals = []
        total_foreign, total_base = 0, 0
        for detail in self.wizard_ids:
            if (detail.account_id == self.account_id or company not in detail.account_id.company_ids
                    or not detail.account_id.active):
                raise ValidationError(_('Seleccione una cuenta contrapartida activa de la misma empresa.'))
            if detail.partner_id.company_id and detail.partner_id.company_id != company:
                raise ValidationError(_('El contacto pertenece a otra empresa.'))
            if detail.analytic_id and detail.analytic_id.company_id and detail.analytic_id.company_id != company:
                raise ValidationError(_('La cuenta analítica pertenece a otra empresa.'))
            sign = 1 if detail.move_type == 'debit' else -1
            amount = sign * currency.round(detail.amount)
            base = company.currency_id.round(amount * rate)
            if company.currency_id.is_zero(base):
                raise ValidationError(_('El importe convertido no puede ser cero.'))
            total_foreign += amount
            total_base += base
            payload = {'name': detail.name or self.name, 'account_id': detail.account_id.id,
                'debit': max(base, 0), 'credit': max(-base, 0),
                'currency_id': currency.id, 'amount_currency': amount,
                'partner_id': detail.partner_id.id}
            if detail.analytic_id:
                payload['analytic_distribution'] = {str(detail.analytic_id.id): 100}
            vals.append(Command.create(payload))
        expected = self.monto if self.doc_type == 'debit' else -self.monto
        if currency.compare_amounts(total_foreign, expected):
            raise ValidationError(_('El total de las contrapartidas no coincide.'))
        vals.append(Command.create({'name': self.name, 'account_id': self.account_id.id,
            'debit': max(-total_base, 0), 'credit': max(total_base, 0),
            'currency_id': currency.id, 'amount_currency': -total_foreign}))
        with self.env.cr.savepoint():
            move = self.env['account.move'].with_company(company).create({
                'move_type': 'entry', 'company_id': company.id, 'journal_id': self.journal_id.id,
                'date': self.fecha, 'ref': self.name, 'line_ids': vals})
            move.action_post()
            bank_line = move.line_ids.filtered(lambda line: line.account_id == self.account_id)
            if len(bank_line) != 1:
                raise ValidationError(_('No se puede identificar la línea bancaria.'))
            self.env['conicliacion.bancaria.line'].create(statement._values_from_move_line(bank_line))
            super(Wizardgenerarmovimiento, self).write({'move_id': move.id})
        return {'type': 'ir.actions.act_window_close'}


class Wizardgenerarmovimientoline(models.TransientModel):
    _name = "conciliacion.wizard.movimientos.line"
    _description = "description"

    @api.onchange("account_id")
    def onchangecuenta(self):
        if self.wizard_id.doc_type:
            if self.wizard_id.doc_type == 'credit':
               self.move_type = 'credit'
        else:
            self.move_type = ''


    wizard_id = fields.Many2one('conciliacion.wizard.movimientos', 'Wizard')
    partner_id = fields.Many2one('res.partner', 'Empresa')
    account_id = fields.Many2one('account.account', 'Cuenta', required=True)
    name = fields.Char('Descripción')
    amount = fields.Float('Monto')
    currency_id = fields.Many2one('res.currency', string='Currency')
    analytic_id = fields.Many2one("account.analytic.account", string="Cuenta Analitica")
    move_type = fields.Selection([('debit', 'Débito'), ('credit', 'Crédito')], 'Débito/Crédito', default='debit', required=True)