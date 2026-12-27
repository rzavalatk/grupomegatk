from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticSupplierPayment(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        roles = ['banks.banks_supplier_payment_manager']
        for xmlid in ('sar.sar_fiscal_seq_user', 'fields_megatk.factura_credito_manager'):
            if cls.env.ref(xmlid, raise_if_not_found=False):
                roles.append(xmlid)
        cls.env.user.sudo().write({'group_ids': [Command.link(cls.env.ref(x).id) for x in roles]})
        cls.manager = new_test_user(cls.env, login='synthetic_supplier_manager',
            groups='account.group_account_manager,banks.banks_supplier_payment_manager',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.reader = new_test_user(cls.env, login='synthetic_supplier_reader',
            groups='account.group_account_readonly,banks.banks_supplier_payment_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Synthetic supplier only', 'company_id': cls.company.id,
            'supplier_rank': 1,
        })
        cls.bank_account = cls.env['account.account'].create({
            'name': 'Synthetic supplier bank', 'code': 'LABSP01',
            'account_type': 'asset_cash', 'company_ids': [Command.set(cls.company.ids)],
        })
        cls.journal = cls.env['account.journal'].create({
            'name': 'Synthetic supplier bank', 'code': 'LSPAY', 'type': 'bank',
            'company_id': cls.company.id, 'default_account_id': cls.bank_account.id,
        })
        cls.sequence = cls.env['ir.sequence'].create({
            'name': 'Synthetic supplier sequence', 'prefix': 'LAB-SP-', 'padding': 4,
            'code': 'transference', 'move_type': 'transference',
            'journal_id': cls.journal.id, 'company_id': cls.company.id,
            'implementation': 'no_gap', 'number_next': 1,
        })

    def _bill(self, partner=None, amount=100, post=True, currency=None):
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': (partner or self.vendor).id,
            'company_id': self.company.id, 'journal_id': self.company_data['default_journal_purchase'].id,
            'currency_id': (currency or self.company.currency_id).id,
            'invoice_date': fields.Date.today(), 'invoice_payment_term_id': self.pay_terms_a.id,
            'invoice_line_ids': [Command.create({
                'name': 'Synthetic supplier item', 'quantity': 1, 'price_unit': amount,
                'account_id': self.company_data['default_account_expense'].id,
                'tax_ids': [Command.clear()],
            })],
        })
        if post:
            bill.action_post()
        return bill

    def _payment(self, amount=40, journal=None, currency=None, rate=1):
        return self.env['banks.payment.invoices.custom'].with_user(self.manager).create({
            'company_id': self.company.id, 'partner_id': self.vendor.id,
            'journal_id': (journal or self.journal).id, 'doc_type': 'transference',
            'bank_reference': 'QA supplier only', 'date': fields.Date.today(),
            'effective_date': fields.Date.today(), 'amount': amount,
            'currency_id': (currency or self.company.currency_id).id, 'currency_rate': rate,
            'es_moneda_base': not currency or currency == self.company.currency_id,
        })

    def test_partial_payment_posts_balanced_and_is_idempotent(self):
        bill = self._bill()
        self._bill(post=False)
        other = self.env['res.partner'].create({'name': 'Unrelated synthetic vendor', 'supplier_rank': 1})
        self._bill(partner=other)
        payment = self._payment()
        payment.get_invoices()
        self.assertEqual(payment.invoice_ids.invoice_id.ids, bill.ids)
        payment.invoice_ids.monto_pago = 40
        payment.post_payment()
        move = payment.move_id
        self.assertEqual(payment.state, 'paid')
        self.assertEqual(move.state, 'posted')
        self.assertEqual(move.company_id, self.company)
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0)
        self.assertAlmostEqual(move.line_ids.filtered(lambda line: line.account_id == self.bank_account).credit, 40)
        self.assertAlmostEqual(bill.amount_residual, 60)
        number = payment.name
        self.assertTrue(number.startswith('LAB-SP-'))
        self.sequence.invalidate_recordset(['number_next_actual'])
        counter = self.sequence.number_next_actual
        payment.post_payment()
        self.assertEqual(payment.move_id, move)
        self.assertEqual(payment.name, number)
        self.sequence.invalidate_recordset(['number_next_actual'])
        self.assertEqual(self.sequence.number_next_actual, counter)
        self.assertAlmostEqual(bill.amount_residual, 60)

    def test_stale_overpayment_rejected_without_new_move(self):
        bill = self._bill()
        pending = self._payment(80)
        pending.get_invoices()
        pending.invoice_ids.monto_pago = 80
        paid = self._payment(40)
        paid.get_invoices()
        paid.invoice_ids.monto_pago = 40
        paid.post_payment()
        self.assertAlmostEqual(bill.amount_residual, 60)
        with self.assertRaises((UserError, ValidationError)), self.cr.savepoint():
            pending.post_payment()
        self.assertFalse(pending.move_id)
        self.assertEqual(pending.state, 'draft')
        self.assertAlmostEqual(bill.amount_residual, 60)

    def test_reader_cannot_post_and_paid_record_cannot_be_rewritten(self):
        self._bill()
        payment = self._payment()
        payment.get_invoices()
        payment.invoice_ids.monto_pago = 40
        denied = payment.with_user(self.reader)
        self.assertEqual(denied.read(['amount'])[0]['amount'], 40)
        with self.assertRaises(AccessError), self.cr.savepoint():
            denied.post_payment()
        self.assertFalse(payment.move_id)
        payment.post_payment()
        for record, vals in [(payment, {'amount': 1}), (payment.invoice_ids, {'monto_pago': 1})]:
            with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                record.write(vals)
        self.assertEqual(payment.amount, 40)
        self.assertEqual(payment.invoice_ids.monto_pago, 40)

    def test_full_payment_and_wrong_vendor_detail_rejection(self):
        bill = self._bill()
        other = self.env['res.partner'].create({'name': 'Wrong synthetic vendor', 'supplier_rank': 1})
        wrong_bill = self._bill(partner=other)
        payment = self._payment(100)
        with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
            payment.write({'invoice_ids': [Command.create(dict(payment._invoice_values(wrong_bill), monto_pago=100))]})
        self.assertFalse(payment.invoice_ids)
        payment.get_invoices()
        payment.invoice_ids.monto_pago = 100
        payment.post_payment()
        self.assertAlmostEqual(bill.amount_residual, 0)
        self.assertAlmostEqual(wrong_bill.amount_residual, 100)
        self.assertEqual(payment.state, 'paid')

    def test_foreign_company_header_and_journal_rejected(self):
        other = self.env['res.company'].sudo().create({'name': 'Synthetic other supplier payment company'})
        self.env.user.sudo().write({'company_ids': [Command.link(other.id)]})
        other_journal = self.env['account.journal'].sudo().with_company(other).create({
            'name': 'Foreign synthetic bank', 'code': 'LSPB', 'type': 'bank',
            'company_id': other.id,
        })
        vendor = self.env['res.partner'].sudo().with_company(other).create({
            'name': 'Foreign synthetic supplier', 'company_id': other.id, 'supplier_rank': 1})
        foreign_payment = self.env['banks.payment.invoices.custom'].with_company(other).create({
            'company_id': other.id, 'partner_id': vendor.id, 'journal_id': other_journal.id,
            'doc_type': 'transference', 'bank_reference': 'Synthetic foreign only',
            'date': fields.Date.today(), 'amount': 100, 'currency_id': other.currency_id.id,
            'currency_rate': 1, 'es_moneda_base': True,
        })
        denied = foreign_payment.with_user(self.manager).with_context(allowed_company_ids=self.company.ids)
        with self.assertRaises(AccessError), self.cr.savepoint():
            denied.read(['amount'])
        with self.assertRaises(AccessError), self.cr.savepoint():
            denied.post_payment()
        self.assertFalse(foreign_payment.move_id)
        own = self._payment()
        with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
            own.write({'journal_id': other_journal.id})
        self.assertEqual(own.journal_id, self.journal)

    def test_foreign_currency_allocation_and_company_currency_balance(self):
        currency = self.env['res.currency'].with_context(active_test=False).search([
            ('id', '!=', self.company.currency_id.id), ('name', 'in', ['USD', 'EUR'])], limit=1)
        self.assertTrue(currency)
        currency.active = True
        self.env['res.currency.rate'].create({
            'currency_id': currency.id, 'company_id': self.company.id,
            'name': fields.Date.today(), 'rate': 0.5,
        })
        rate = currency._convert(1, self.company.currency_id, self.company, fields.Date.today(), round=False)
        self.assertAlmostEqual(rate, 2)
        account = self.env['account.account'].create({
            'name': 'Synthetic FX supplier bank', 'code': 'LABSP02', 'currency_id': currency.id,
            'account_type': 'asset_cash', 'company_ids': [Command.set(self.company.ids)]})
        journal = self.env['account.journal'].create({
            'name': 'Synthetic FX supplier journal', 'code': 'LSPFX', 'type': 'bank',
            'company_id': self.company.id, 'default_account_id': account.id,
            'currency_id': currency.id})
        self.env['ir.sequence'].create({
            'name': 'Synthetic FX supplier sequence', 'prefix': 'LAB-FX-', 'padding': 4,
            'code': 'transference', 'move_type': 'transference', 'journal_id': journal.id,
            'company_id': self.company.id, 'implementation': 'no_gap', 'number_next': 1})
        bill = self._bill(currency=currency)
        payment = self._payment(journal=journal, currency=currency, rate=rate)
        payment.get_invoices()
        self.assertEqual(payment.invoice_ids.invoice_id, bill)
        payment.invoice_ids.monto_pago = 40
        payment.post_payment()
        bank_line = payment.move_id.line_ids.filtered(lambda l: l.account_id == account)
        self.assertAlmostEqual(bank_line.credit, 80)
        self.assertAlmostEqual(bank_line.amount_currency, -40)
        self.assertAlmostEqual(bill.amount_residual, 60)
        self.assertAlmostEqual(sum(payment.move_id.line_ids.mapped('balance')), 0)
