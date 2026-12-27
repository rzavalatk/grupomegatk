# -*- coding: utf-8 -*-
from math import isfinite

from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class BanksPayment(models.Model):
    _name = 'banks.payment.invoices.custom'
    _order = 'effective_date asc'
    _inherit = ['mail.thread']
    _description = 'Account Payment / banks'

    bank_reference = fields.Char('Referencia de pago', required=True)
    journal_id = fields.Many2one('account.journal', 'Banco/Efectivo', required=True)
    effective_date = fields.Date('Fecha efectiva', help='Fecha del deposito del cheque')
    invoice_ids = fields.One2many('banks.payment.line.custom', 'pago_id', string='Facturas')
    partner_id = fields.Many2one('res.partner', 'Proveedor', required=True, domain=[('supplier_rank', '>', 0)])
    amount = fields.Float('Monto a pagar', required=True)
    date = fields.Date('Fecha de registro', required=True)
    name = fields.Char('Numero', copy=False)
    move_id = fields.Many2one('account.move', 'Asiento Contable', ondelete='restrict', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Borrador'), ('paid', 'Pagado'), ('cancel', 'Cancelado')],
                             string='Estado', index=True, readonly=True, default='draft', copy=False)
    notes = fields.Text('Notas')
    currency_id = fields.Many2one('res.currency', string='Moneda')
    diferencia = fields.Float('Diferencia', compute='get_diferencia')
    doc_type = fields.Selection([('check', 'Cheque'), ('transference', 'Transferencia'), ('otro', 'Otro')],
                                string='Tipo de Transaccion', required=True)
    msg = fields.Char('Error de configuracion', compute='get_msg_number')
    number_calc = fields.Char('Numero previsto', compute='get_msg_number')
    company_id = fields.Many2one('res.company', 'Empresa', default=lambda self: self.env.company, required=True)
    es_moneda_base = fields.Boolean('Es moneda base')
    currency_rate = fields.Float('Tasa de Cambio', digits=(12, 6))

    def _check_supplier_manager(self):
        if not self.env.user.has_group('banks.banks_supplier_payment_manager'):
            raise AccessError(_('Solo el responsable de pagos a proveedores puede modificar o registrar el pago.'))
        self.check_access('write')

    def _check_draft_payment(self):
        if any(rec.state != 'draft' or rec.move_id for rec in self):
            raise UserError(_('No puede modificar un pago contabilizado o cancelado.'))

    def _sequence(self):
        self.ensure_one()
        return self.journal_id.secuencia_ids.filtered(
            lambda seq: seq.active and seq.company_id == self.company_id
            and seq.journal_id == self.journal_id
            and (seq.move_type == self.doc_type or seq.code == self.doc_type))

    def get_sequence(self):
        sequence = self._sequence()
        return sequence.id if len(sequence) == 1 else False

    def get_char_seq(self, journal_id, doc_type):
        journal = self.env['account.journal'].browse(journal_id).exists()
        if not journal:
            return False
        journal.check_access('read')
        sequences = journal.secuencia_ids.filtered(
            lambda seq: seq.active and seq.company_id == journal.company_id
            and (seq.move_type == doc_type or seq.code == doc_type))
        if len(sequences) == 1:
            sequence = sequences[0]
            return sequence.get_next_char(sequence.number_next_actual)
        return False

    def update_seq(self):
        # No cross-journal or cross-company draft renumbering.
        # The displayed preview does not reserve an accounting number.
        return True

    @api.depends('invoice_ids.monto_pago', 'amount')
    def get_diferencia(self):
        for record in self:
            record.diferencia = record.amount - sum(record.invoice_ids.mapped('monto_pago'))

    @api.depends('journal_id', 'doc_type', 'company_id', 'state')
    def get_msg_number(self):
        for record in self:
            record.msg = False
            record.number_calc = record.name
            if record.state == 'draft' and record.journal_id and record.doc_type:
                sequence = record._sequence()
                record.number_calc = False
                if len(sequence) == 1:
                    record.number_calc = sequence.get_next_char(sequence.number_next_actual)
                else:
                    record.msg = _('Configure una numeracion unica para el banco y tipo de transaccion.')

    @api.onchange('currency_id', 'date', 'effective_date', 'company_id')
    def onchangecurrency(self):
        for record in self:
            if record.currency_id and record.company_id:
                record.es_moneda_base = record.currency_id == record.company_id.currency_id
                record.currency_rate = record.currency_id._convert(
                    1, record.company_id.currency_id, record.company_id,
                    record.effective_date or record.date or fields.Date.context_today(record), round=False)

    @api.onchange('journal_id')
    def onchangejournal(self):
        for record in self:
            if record.journal_id:
                record.currency_id = record.journal_id.currency_id or record.company_id.currency_id
                record.onchangecurrency()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group('banks.banks_supplier_payment_manager'):
            raise AccessError(_('Solo el responsable puede preparar pagos a proveedores.'))
        prepared = []
        for values in vals_list:
            vals = dict(values)
            if vals.get('state', 'draft') != 'draft' or vals.get('move_id'):
                raise ValidationError(_('El pago nuevo debe estar en borrador y sin asiento.'))
            company = self.env['res.company'].browse(vals.get('company_id') or self.env.company.id)
            journal = self.env['account.journal'].browse(vals.get('journal_id'))
            if company not in self.env.companies or journal.company_id != company:
                raise ValidationError(_('El diario y el pago deben pertenecer a la misma empresa autorizada.'))
            vals['company_id'] = company.id
            vals.setdefault('currency_id', (journal.currency_id or company.currency_id).id)
            currency = self.env['res.currency'].browse(vals['currency_id'])
            vals.setdefault('currency_rate', currency._convert(
                1, company.currency_id, company, vals.get('effective_date') or vals.get('date')
                or fields.Date.context_today(self), round=False))
            vals['es_moneda_base'] = currency == company.currency_id
            # A draft preview is not a reserved number.
            vals['name'] = self.get_char_seq(journal.id, vals.get('doc_type')) or False
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        self._check_supplier_manager()
        if set(vals) <= {'notes'}:
            return super().write(vals)
        self._check_draft_payment()
        if {'state', 'move_id', 'name'} & set(vals):
            raise ValidationError(_('El estado, asiento y numero se asignan al registrar el pago.'))
        result = super().write(vals)
        self._validate_header()
        return result

    def unlink(self):
        self._check_supplier_manager()
        self._check_draft_payment()
        return super().unlink()

    @api.constrains('company_id', 'journal_id', 'partner_id', 'currency_id')
    def _validate_header(self):
        for rec in self:
            if rec.company_id not in rec.env.companies or rec.journal_id.company_id != rec.company_id:
                raise ValidationError(_('El diario y el pago deben pertenecer a la misma empresa autorizada.'))
            if rec.partner_id.company_id and rec.partner_id.company_id != rec.company_id:
                raise ValidationError(_('El proveedor pertenece a otra empresa.'))
            if rec.journal_id.type not in ('bank', 'cash'):
                raise ValidationError(_('Seleccione un diario de banco o efectivo.'))
            if rec.currency_id and rec.currency_id != (rec.journal_id.currency_id or rec.company_id.currency_id):
                raise ValidationError(_('La moneda del pago debe coincidir con la moneda del diario.'))

    def _open_bills_domain(self):
        self.ensure_one()
        return [
            ('company_id', '=', self.company_id.id),
            ('partner_id', '=', self.partner_id.id),
            ('move_type', '=', 'in_invoice'), ('state', '=', 'posted'),
            ('currency_id', '=', self.currency_id.id), ('amount_residual', '>', 0),
        ]

    def _invoice_values(self, bill):
        return {'partner_id': bill.partner_id.id, 'number': bill.numero_factura or bill.name,
                'date_invoice': bill.invoice_date, 'date_due': bill.invoice_date_due,
                'name': bill.name, 'invoice_id': bill.id, 'amount_total': bill.amount_total,
                'residual': bill.amount_residual, 'state': 'open'}

    def get_invoices(self):
        self.ensure_one()
        self._check_supplier_manager()
        self._check_draft_payment()
        self._validate_header()
        bills = self.env['account.move'].search(self._open_bills_domain(), order='invoice_date_due, id')
        if not bills:
            raise UserError(_('No existen facturas pendientes de este proveedor en esta empresa y moneda.'))
        self.write({'invoice_ids': [Command.delete(line.id) for line in self.invoice_ids] + [Command.create(self._invoice_values(b)) for b in bills]})

    def _lock_for_posting(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM banks_payment_invoices_custom WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        self.invoice_ids.invalidate_recordset()

    def post_payment(self):
        self.ensure_one()
        self._check_supplier_manager()
        self._lock_for_posting()
        if self.state == 'paid' and self.move_id:
            return self.move_id.id
        self._check_draft_payment()
        self._validate_header()
        currency = self.currency_id
        company = self.company_id
        if not currency or not isfinite(self.amount) or currency.compare_amounts(self.amount, 0) <= 0:
            raise UserError(_('El monto debe ser mayor que cero.'))
        rate = self.currency_rate
        if not isfinite(rate) or rate <= 0 or (currency == company.currency_id and rate != 1):
            raise UserError(_('La tasa de cambio del pago no es valida.'))
        lines = self.invoice_ids
        if not lines or any(not isfinite(l.monto_pago) or currency.compare_amounts(l.monto_pago, 0) < 0 for l in lines):
            raise UserError(_('Revise los importes de las facturas.'))
        positive = lines.filtered(lambda l: currency.compare_amounts(l.monto_pago, 0) > 0)
        if not positive or currency.compare_amounts(sum(positive.mapped('monto_pago')), self.amount):
            raise UserError(_('Existen diferencias entre el pago y las facturas.'))
        bills = positive.invoice_id
        if len(bills) != len(positive):
            raise ValidationError(_('No repita una factura en el mismo pago.'))
        bills.check_access('read')
        bills.flush_recordset()
        self.env.cr.execute('SELECT id FROM account_move WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(bills.ids)])
        bills.invalidate_recordset()
        payable_lines = bills.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable')
        payable_lines.check_access('read')
        if payable_lines:
            payable_lines.flush_recordset()
            self.env.cr.execute('SELECT id FROM account_move_line WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(payable_lines.ids)])
            payable_lines.invalidate_recordset()
            bills.invalidate_recordset(['amount_residual'])
        if bills - bills.filtered_domain(self._open_bills_domain()):
            raise ValidationError(_('Una factura no esta pendiente o no coincide con proveedor, empresa o moneda.'))
        sequence = self._sequence()
        if len(sequence) != 1:
            raise UserError(_('Configure una numeracion unica para este diario y tipo de transaccion.'))
        bank_account = self.journal_id.default_account_id
        if not bank_account or bank_account.account_type != 'asset_cash':
            raise UserError(_('Configure la cuenta de banco o efectivo del diario.'))
        values = []
        allocations = []
        total_base = 0
        total_foreign = 0
        for detail in positive:
            bill = detail.invoice_id
            amount = currency.round(detail.monto_pago)
            if currency.compare_amounts(amount, bill.amount_residual) > 0:
                raise ValidationError(_('El monto supera el saldo pendiente de la factura.'))
            open_lines = payable_lines.filtered(lambda l: l.move_id == bill and not l.reconciled)
            account = open_lines.account_id
            if len(account) != 1 or not open_lines or not account.reconcile:
                raise ValidationError(_('La factura debe tener una cuenta por pagar conciliable.'))
            base = company.currency_id.round(amount * rate)
            if company.currency_id.is_zero(base):
                raise ValidationError(_('El importe convertido no puede ser cero.'))
            total_base += base
            total_foreign += amount
            label = _('Pago de factura %(number)s (ID %(invoice_id)s)', number=bill.name, invoice_id=bill.id)
            values.append(Command.create({
                'name': label, 'account_id': account.id,
                'partner_id': bill.commercial_partner_id.id, 'debit': base,
                'credit': 0, 'currency_id': currency.id, 'amount_currency': amount,
            }))
            allocations.append((bill, account, label, open_lines))
        values.append(Command.create({
            'name': _('Pago de proveedores'), 'account_id': bank_account.id,
            'partner_id': self.partner_id.commercial_partner_id.id,
            'credit': total_base, 'debit': 0,
            'currency_id': currency.id, 'amount_currency': -total_foreign,
        }))
        # Reserve one number only, for this journal and company, inside the
        # same transaction. Never write directly to posted state.
        with self.env.cr.savepoint():
            number = sequence.next_by_id()
            if not number:
                raise UserError(_('No se pudo reservar el numero del pago.'))
            move = self.env['account.move'].with_company(company).create({
                'move_type': 'entry', 'company_id': company.id, 'journal_id': self.journal_id.id,
                'date': self.effective_date or self.date, 'ref': self.bank_reference,
                'name': number, 'line_ids': values,
            })
            move.action_post()
            for bill, account, label, open_lines in allocations:
                credits = move.line_ids.filtered(lambda l: l.account_id == account and l.name == label and l.debit > 0)
                if len(credits) != 1:
                    raise ValidationError(_('No se pudo identificar unicamente la contrapartida de la factura.'))
                (open_lines | credits).reconcile()
            super(BanksPayment, self).write({'move_id': move.id, 'state': 'paid', 'name': number})
        return move.id


class BanksPayemtline(models.Model):
    _name = 'banks.payment.line.custom'
    _description = 'Detalle de pago a proveedores'

    pago_id = fields.Many2one('banks.payment.invoices.custom', 'Pago')
    partner_id = fields.Many2one('res.partner', 'Proveedor')
    number = fields.Char('Numero de factura')
    date_invoice = fields.Date('Fecha de factura')
    date_due = fields.Date('Fecha de vencimiento')
    name = fields.Char('Referencia')
    invoice_id = fields.Many2one('account.move', string='Facturas')
    amount_total = fields.Float('Total de factura')
    residual = fields.Float('Saldo de pendiente')
    monto_pago = fields.Float('Monto a pagar')
    state = fields.Selection([('draft', 'Draft'), ('proforma', 'Pro-forma'), ('proforma2', 'Pro-forma'),
                              ('open', 'Open'), ('paid', 'Paid'), ('cancel', 'Cancelled')],
                             string='Status', index=True, readonly=True, default='draft')
    currency_id = fields.Many2one('res.currency', string='Moneda', related='invoice_id.currency_id')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            parent = self.env['banks.payment.invoices.custom'].browse(vals.get('pago_id')).exists()
            if not parent:
                raise ValidationError(_('El detalle debe pertenecer a un pago.'))
            parent._check_supplier_manager()
            parent._check_draft_payment()
        return super().create(vals_list)

    def write(self, vals):
        parents = self.pago_id
        if 'pago_id' in vals:
            if not vals['pago_id']:
                raise ValidationError(_('El detalle debe permanecer vinculado al pago.'))
            parents |= self.env['banks.payment.invoices.custom'].browse(vals['pago_id'])
        parents._check_supplier_manager()
        parents._check_draft_payment()
        return super().write(vals)

    def unlink(self):
        self.pago_id._check_supplier_manager()
        self.pago_id._check_draft_payment()
        return super().unlink()

    @api.constrains('pago_id', 'invoice_id')
    def _validate_invoice_scope(self):
        for detail in self:
            if not detail.pago_id or not detail.invoice_id:
                raise ValidationError(_('El detalle requiere un pago y una factura.'))
            detail.invoice_id.check_access('read')
            if not detail.invoice_id.filtered_domain(detail.pago_id._open_bills_domain()):
                raise ValidationError(_('La factura debe estar pendiente y pertenecer al proveedor, empresa y moneda del pago.'))

    @api.onchange('monto_pago')
    def validated_amount(self):
        if self.currency_id and self.currency_id.compare_amounts(self.monto_pago, self.residual) > 0:
            raise UserError(_('El monto ingresado es mayor que el saldo de la factura.'))
