# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError


class PaymentInvoice(models.TransientModel):
    _name = 'banks.invoice.payment.supplier'
    _description = 'Wizard para el pago de facturas de proveedores'

    def _active_bill(self):
        if self.env.context.get('active_model') != 'account.move':
            raise UserError(_('Abra una factura de proveedor antes de registrar el pago.'))
        bill = self.env['account.move'].browse(self.env.context.get('active_id')).exists()
        if not bill:
            raise UserError(_('Seleccione una factura pendiente de proveedor.'))
        bill.check_access('read')
        if bill.move_type != 'in_invoice' or bill.state != 'posted' or bill.amount_residual <= 0:
            raise UserError(_('Seleccione una factura pendiente de proveedor.'))
        if bill.company_id not in self.env.companies:
            raise AccessError(_('La factura pertenece a otra empresa.'))
        return bill

    def _get_invoice_number(self):
        return self._active_bill().name if self.env.context.get('active_id') else False

    def _get_amount(self):
        return self._active_bill().amount_residual if self.env.context.get('active_id') else 0

    @api.depends('journal_id', 'doc_type')
    def get_msg_number(self):
        for record in self:
            record.name = False
            record.msg = False
            if record.journal_id and record.doc_type:
                record.name = self.env['banks.payment.invoices.custom'].get_char_seq(
                    record.journal_id.id, record.doc_type)
                if not record.name:
                    record.msg = _('Configure una numeracion unica para este diario y tipo de transaccion.')

    fecha = fields.Date(string='Fecha', required=True, default=fields.Date.context_today)
    journal_id = fields.Many2one('account.journal', 'Diario', required=True, domain=[('type', 'in', ['bank', 'cash'])])
    name = fields.Char(string='Numero', compute='get_msg_number')
    amount = fields.Float('Monto a Pagar', required=True, default=_get_amount)
    currency_id = fields.Many2one('res.currency', string='Moneda')
    invoice_number = fields.Char('# de Factura', readonly=True, default=_get_invoice_number)
    doc_type = fields.Selection([('check', 'Cheque'), ('transference', 'Transferencia'), ('otro', 'Otro')],
                                string='Tipo de Transaccion', required=True)
    msg = fields.Char(compute='get_msg_number')
    ref = fields.Char('Referencia de pago', required=True)
    payment_id = fields.Many2one('banks.payment.invoices.custom', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('payment_id') for vals in vals_list):
            raise AccessError(_('El pago se asigna al registrar.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'payment_id' in vals:
            raise AccessError(_('El pago se asigna al registrar.'))
        return super().write(vals)

    def action_pago(self):
        self.ensure_one()
        if not self.env.user.has_group('banks.banks_supplier_payment_manager'):
            raise AccessError(_('Solo el responsable puede registrar pagos a proveedores.'))
        self.check_access('write')
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM banks_invoice_payment_supplier WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        if self.payment_id and self.payment_id.state == 'paid':
            return {'type': 'ir.actions.act_window_close'}
        bill = self._active_bill()
        Payment = self.env['banks.payment.invoices.custom'].with_company(bill.company_id)
        if self.journal_id.company_id != bill.company_id:
            raise UserError(_('Seleccione un diario de la misma empresa de la factura.'))
        if bill.currency_id.compare_amounts(self.amount, 0) <= 0 or bill.currency_id.compare_amounts(self.amount, bill.amount_residual) > 0:
            raise UserError(_('El pago debe ser positivo y no superar el saldo pendiente.'))
        payment = Payment.create({
            'bank_reference': self.ref, 'effective_date': self.fecha, 'date': self.fecha,
            'journal_id': self.journal_id.id, 'partner_id': bill.partner_id.id,
            'doc_type': self.doc_type, 'amount': self.amount, 'company_id': bill.company_id.id,
            'currency_id': bill.currency_id.id,
        })
        payment.write({'invoice_ids': [Command.create(dict(payment._invoice_values(bill), monto_pago=self.amount))]})
        payment.post_payment()
        super(PaymentInvoice, self).write({'payment_id': payment.id})
        return {'type': 'ir.actions.act_window_close'}
