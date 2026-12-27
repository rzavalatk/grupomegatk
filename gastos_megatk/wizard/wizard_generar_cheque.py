# -*- coding: utf-8 -*-
from math import isfinite
from odoo import api, Command, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WizardGenerarCheque(models.TransientModel):
    _name = 'gastos.megatk.wizard.cheque'
    _description = 'Desembolso de gastos'

    def _get_expense(self):
        if self.env.context.get('active_model') != 'gastos.megatk':
            return self.env['gastos.megatk']
        return self.env['gastos.megatk'].browse(self.env.context.get('active_id')).exists()

    def get_company(self):
        return self._get_expense().company_id

    @api.onchange('currency_id','fecha','company_id')
    def onchangecurrency(self):
        for rec in self:
            if rec.currency_id and rec.company_id:
                rec.es_moneda_base = rec.currency_id == rec.company_id.currency_id
                rec.currency_rate = rec.currency_id._convert(1, rec.company_id.currency_id,
                    rec.company_id, rec.fecha or fields.Date.context_today(rec), round=False)

    fecha = fields.Date("Fecha de cheque/transferencia", required=True)
    name = fields.Char("Descripción del cheque", required=True)
    company_id = fields.Many2one("res.company", "Empresa", required=True, default=get_company)
    banco_id = fields.Many2one("account.journal", "Banco", required=True)
    monto = fields.Float("Total de anticipo")
    doc_type = fields.Selection([('check', 'Cheque'), ('transference', 'Transferencia'),('debit','Débito')], string='Tipo de Transacción', required=True)

    currency_id = fields.Many2one("res.currency", "Moneda", default=lambda self: self.env.company.currency_id, domain=[('active', '=', True)])
    es_moneda_base = fields.Boolean("Es moneda base")
    currency_rate = fields.Float("Tasa de Cambio", digits=(12, 6), default=1.0)

    expense_id = fields.Many2one('gastos.megatk', readonly=True, default=_get_expense)

    def generate_cheque(self):
        self.ensure_one()
        self.check_access('write')
        expense = self.expense_id
        if not expense:
            raise ValidationError(_('Abra el asistente desde una solicitud de gastos.'))
        expense._check_manager('desembolso')
        expense._lock_expense()
        if expense.state == 'desembolso' and (expense.banco_id or expense.banco_debit_id):
            return {'type':'ir.actions.act_window_close'}
        expense._require_state(('aprobado',))
        if expense.banco_id or expense.banco_debit_id:
            raise ValidationError(_('Ya existe un documento para el anticipo.'))
        company = expense.company_id
        currency = self.currency_id or company.currency_id
        if self.company_id != company or self.banco_id.company_id != company:
            raise ValidationError(_('El banco y la solicitud deben ser de la misma empresa.'))
        if self.banco_id.type not in ('bank','cash') or currency != (self.banco_id.currency_id or company.currency_id):
            raise ValidationError(_('Seleccione un banco de la misma moneda.'))
        if not isfinite(self.monto) or currency.compare_amounts(self.monto,0) <= 0:
            raise UserError(_('El monto debe ser mayor que cero.'))
        rate = self.currency_rate
        if not isfinite(rate) or rate <= 0 or (currency == company.currency_id and rate != 1):
            raise ValidationError(_('Tasa de cambio inválida.'))
        expense._check_account(expense.cuenta_anticipo_id)
        line = {'account_id':expense.cuenta_anticipo_id.id,'move_type':'debit',
                'name':self.name,'amount':currency.round(self.monto),
                'partner_id':expense.empleado_solicitud.id}
        values = {'company_id':company.id,'journal_id':self.banco_id.id,'date':self.fecha,
                  'total':currency.round(self.monto),'es_moneda_base':currency == company.currency_id,
                  'currency_rate':rate,'currency_id':currency.id,'doc_type':self.doc_type}
        if self.doc_type == 'debit':
            model = self.env['banks.debit'].with_company(company)
            values.update(name=self.name,debit_line=[Command.create(line)])
        else:
            model = self.env['banks.check'].with_company(company)
            values.update(memo=self.name,name=expense.empleado_solicitud.name.split('/',1)[-1],
                          check_lines=[Command.create(line)])
        with self.env.cr.savepoint():
            document = model.create(values)
            document.action_validate()
            # Banks retains its current draft-journal-entry workflow.
            advance_lines = document.move_id.line_ids.filtered(
                lambda aml: aml.account_id == expense.cuenta_anticipo_id)
            expected = company.currency_id.round(self.monto * rate)
            if len(advance_lines) != 1 or company.currency_id.compare_amounts(advance_lines.balance, expected):
                raise ValidationError(_('El asiento no coincide con el anticipo en moneda base.'))
            expense._register_disbursement(document, expected)
        return {'type':'ir.actions.act_window_close'}
