from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticCustomerDeposit(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        roles = ['account_pdc.group_deposito_custom_manager', 'account_pdc.group_deposito_custom_validate']
        for xmlid in ('sar.sar_fiscal_seq_user', 'fields_megatk.factura_credito_manager'):
            if cls.env.ref(xmlid, raise_if_not_found=False):
                roles.append(xmlid)
        cls.env.user.sudo().write({'group_ids': [Command.link(cls.env.ref(x).id) for x in roles]})
        cls.manager = new_test_user(cls.env, login='synthetic_customer_deposit_manager',
            groups='account.group_account_manager,account_pdc.group_deposito_custom_manager,account_pdc.group_deposito_custom_validate',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.reader = new_test_user(cls.env, login='synthetic_customer_deposit_reader',
            groups='account.group_account_readonly,account_pdc.group_deposito_custom_lectura',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.customer = cls.env['res.partner'].create({
            'name': 'Synthetic customer deposit only', 'company_id': cls.company.id,
            'customer_rank': 1,
        })
        cls.bank_account = cls.env['account.account'].create({
            'name': 'Synthetic customer deposit bank', 'code': 'LABCD01',
            'account_type': 'asset_cash', 'company_ids': [Command.set(cls.company.ids)],
        })
        cls.journal = cls.env['account.journal'].create({
            'name': 'Synthetic customer deposit bank', 'code': 'LCDAY', 'type': 'bank',
            'company_id': cls.company.id, 'default_account_id': cls.bank_account.id,
        })
        # Adjust the original sequence only in the synthetic test database.
        if not (cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-')
                or cls.env.cr.dbname == 'account_pdc_synthetic_ci'):
            raise AssertionError('Customer deposit tests require an isolated synthetic database')
        cls.sequence = cls.env.ref('account_pdc.seq_pago_custom_type1')
        cls.sequence.sudo().write({
            'name': 'Synthetic customer deposit sequence', 'prefix': 'LAB-CD-', 'padding': 4,
            'company_id': cls.company.id, 'implementation': 'no_gap', 'number_next': 1,
        })

    def _invoice(self, partner=None, amount=100, post=True, currency=None):
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': (partner or self.customer).id,
            'company_id': self.company.id, 'journal_id': self.company_data['default_journal_sale'].id,
            'currency_id': (currency or self.company.currency_id).id,
            'invoice_date': fields.Date.today(), 'invoice_payment_term_id': self.pay_terms_a.id,
            'invoice_line_ids': [Command.create({
                'name': 'Synthetic customer deposit item', 'quantity': 1, 'price_unit': amount,
                'account_id': self.company_data['default_account_revenue'].id,
                'tax_ids': [Command.clear()],
            })],
        })
        if post:
            invoice.action_post()
        return invoice

    def _payment(self, amount=40, journal=None, currency=None, rate=1):
        return self.env['account.payment.invoices.custom'].with_user(self.manager).create({
            'company_id': self.company.id, 'partner_id': self.customer.id,
            'journal_id': (journal or self.journal).id,
            'bank_reference': 'QA customer deposit only', 'date': fields.Date.today(),
            'effective_date': fields.Date.today(), 'amount': amount,
            'currency_id': (currency or self.company.currency_id).id, 'currency_rate': rate,
            'es_moneda_base': not currency or currency == self.company.currency_id,
        })

    def test_partial_payment_posts_balanced_and_is_idempotent(self):
        invoice = self._invoice()
        self._invoice(post=False)
        other = self.env['res.partner'].create({'name': 'Unrelated synthetic customer', 'customer_rank': 1})
        self._invoice(partner=other)
        payment = self._payment()
        payment.get_invoices()
        self.assertEqual(payment.line_ids.invoice_id.ids, invoice.ids)
        payment.line_ids.monto_pago = 40
        payment.post_payment()
        move = payment.move_id
        self.assertEqual(payment.state, 'paid')
        self.assertEqual(move.state, 'posted')
        self.assertEqual(move.company_id, self.company)
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0)
        self.assertAlmostEqual(move.line_ids.filtered(lambda line: line.account_id == self.bank_account).debit, 40)
        self.assertAlmostEqual(invoice.amount_residual, 60)
        number = payment.name
        self.assertTrue(number.startswith('LAB-CD-'))
        self.sequence.invalidate_recordset(['number_next_actual'])
        counter = self.sequence.number_next_actual
        payment.post_payment()
        self.assertEqual(payment.move_id, move)
        self.assertEqual(payment.name, number)
        self.sequence.invalidate_recordset(['number_next_actual'])
        self.assertEqual(self.sequence.number_next_actual, counter)
        self.assertAlmostEqual(invoice.amount_residual, 60)

    def test_stale_overpayment_rejected_without_new_move(self):
        invoice = self._invoice()
        pending = self._payment(80)
        pending.get_invoices()
        pending.line_ids.monto_pago = 80
        paid = self._payment(40)
        paid.get_invoices()
        paid.line_ids.monto_pago = 40
        paid.post_payment()
        self.assertAlmostEqual(invoice.amount_residual, 60)
        with self.assertRaises((UserError, ValidationError)), self.cr.savepoint():
            pending.post_payment()
        self.assertFalse(pending.move_id)
        self.assertEqual(pending.state, 'draft')
        self.assertAlmostEqual(invoice.amount_residual, 60)

    def test_reader_cannot_post_and_paid_record_cannot_be_rewritten(self):
        self._invoice()
        payment = self._payment()
        payment.get_invoices()
        payment.line_ids.monto_pago = 40
        denied = payment.with_user(self.reader)
        self.assertEqual(denied.read(['amount'])[0]['amount'], 40)
        with self.assertRaises(AccessError), self.cr.savepoint():
            denied.post_payment()
        self.assertFalse(payment.move_id)
        payment.post_payment()
        for record, vals in [(payment, {'amount': 1}), (payment.line_ids, {'monto_pago': 1})]:
            with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                record.write(vals)
        self.assertEqual(payment.amount, 40)
        self.assertEqual(payment.line_ids.monto_pago, 40)

    def test_full_payment_and_wrong_customer_detail_rejection(self):
        invoice = self._invoice()
        other = self.env['res.partner'].create({'name': 'Wrong synthetic customer', 'customer_rank': 1})
        wrong_invoice = self._invoice(partner=other)
        payment = self._payment(100)
        with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
            payment.write({'line_ids': [Command.create(dict(payment._invoice_values(wrong_invoice), monto_pago=100))]})
        self.assertFalse(payment.line_ids)
        payment.get_invoices()
        payment.line_ids.monto_pago = 100
        payment.post_payment()
        self.assertAlmostEqual(invoice.amount_residual, 0)
        self.assertAlmostEqual(wrong_invoice.amount_residual, 100)
        self.assertEqual(payment.state, 'paid')

    def test_foreign_company_header_and_journal_rejected(self):
        other = self.env['res.company'].sudo().create({'name': 'Synthetic other customer_deposit payment company'})
        self.env.user.sudo().write({'company_ids': [Command.link(other.id)]})
        other_journal = self.env['account.journal'].sudo().with_company(other).create({
            'name': 'Foreign synthetic bank', 'code': 'LCDB', 'type': 'bank',
            'company_id': other.id,
        })
        customer = self.env['res.partner'].sudo().with_company(other).create({
            'name': 'Foreign synthetic customer_deposit', 'company_id': other.id, 'customer_rank': 1})
        foreign_payment = self.env['account.payment.invoices.custom'].with_company(other).create({
            'company_id': other.id, 'partner_id': customer.id, 'journal_id': other_journal.id,
            'bank_reference': 'Synthetic foreign only', 'effective_date': fields.Date.today(),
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
            'name': 'Synthetic FX customer deposit bank', 'code': 'LABCD02', 'currency_id': currency.id,
            'account_type': 'asset_cash', 'company_ids': [Command.set(self.company.ids)]})
        journal = self.env['account.journal'].create({
            'name': 'Synthetic FX customer_deposit journal', 'code': 'LCDFX', 'type': 'bank',
            'company_id': self.company.id, 'default_account_id': account.id,
            'currency_id': currency.id})
        invoice = self._invoice(currency=currency)
        payment = self._payment(journal=journal, currency=currency, rate=rate)
        payment.get_invoices()
        self.assertEqual(payment.line_ids.invoice_id, invoice)
        payment.line_ids.monto_pago = 40
        payment.post_payment()
        bank_line = payment.move_id.line_ids.filtered(lambda l: l.account_id == account)
        self.assertAlmostEqual(bank_line.debit, 80)
        self.assertAlmostEqual(bank_line.amount_currency, 40)
        self.assertAlmostEqual(invoice.amount_residual, 60)
        self.assertAlmostEqual(sum(payment.move_id.line_ids.mapped('balance')), 0)

    def test_preparer_without_validation_group_cannot_post(self):
        self._invoice()
        preparer = new_test_user(self.env, login='synthetic_deposit_preparer',
            groups='account.group_account_manager,account_pdc.group_deposito_custom_manager',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        deposit = self._payment().with_user(preparer)
        deposit.get_invoices()
        deposit.line_ids.monto_pago = 40
        with self.assertRaises(AccessError), self.cr.savepoint():
            deposit.post_payment()
        self.assertFalse(deposit.move_id)
        self.assertEqual(deposit.state, 'draft')

    def test_duplicate_invoice_lines_rejected_without_posting(self):
        invoice = self._invoice()
        deposit = self._payment(80)
        deposit.get_invoices()
        deposit.line_ids.monto_pago = 40
        deposit.write({'line_ids': [Command.create(dict(deposit._invoice_values(invoice), monto_pago=40))]})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            deposit.post_payment()
        self.assertFalse(deposit.move_id)
        self.assertAlmostEqual(invoice.amount_residual, 100)
