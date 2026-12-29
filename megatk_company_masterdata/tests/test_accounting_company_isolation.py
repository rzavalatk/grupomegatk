from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestFourCompanyAccountingIsolation(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.hnl = cls.env.ref('base.HNL')
        cls.usd = cls.env.ref('base.USD')
        (cls.hnl | cls.usd).active = True
        cls.today = fields.Date.today()
        cls.data = []
        cls.customers, cls.vendors, cls.products, cls.users = {}, {}, {}, {}
        for pos, name in enumerate(('QA MEGATK ledger', 'QA MEDITEK ledger', 'QA LENKA ledger', 'QA KLAM ledger')):
            currency = cls.usd if pos == 3 else cls.hnl
            data = cls.setup_other_company(name=name, currency_id=currency.id)
            company = data['company']
            cls.data.append(data)
            cls.env.user.sudo().write({'company_ids': [Command.link(company.id)]})
            if currency == cls.hnl:
                cls.env['res.currency.rate'].sudo().create({
                    'name': cls.today, 'company_id': company.id,
                    'currency_id': cls.usd.id, 'rate': 1.0 / (25 + pos)})
            for holder, rank, label in ((cls.customers, 'customer_rank', 'customer'),
                                        (cls.vendors, 'supplier_rank', 'vendor')):
                holder[company.id] = cls.env['res.partner'].sudo().with_company(company).create({
                    'name': name + ' ' + label, 'company_id': company.id, rank: 1,
                    'property_account_receivable_id': data['default_account_receivable'].id,
                    'property_account_payable_id': data['default_account_payable'].id})
            cls.products[company.id] = cls.env['product.product'].sudo().with_company(company).create({
                'name': name + ' product', 'company_id': company.id, 'sale_ok': True,
                'purchase_ok': True, 'list_price': 100,
                'property_account_income_id': data['default_account_revenue'].id,
                'property_account_expense_id': data['default_account_expense'].id})
            cls.users[company.id] = new_test_user(cls.env, login='qa_four_ledger_%s' % pos,
                groups='base.group_user,account.group_account_manager,sales_team.group_sale_salesman,'
                       'fields_megatk.facturar_sin_cotizacion,fields_megatk.factura_credito_manager,'
                       'sar.sar_fiscal_seq_user,precios_megatk.usuario_lista_precio_megatk',
                company_id=company.id, company_ids=[Command.set(company.ids)])
            company.sudo().write({'megatk_strict_masterdata': True})

    def _moves(self, data):
        company = data['company']
        return self.env['account.move'].with_user(self.users[company.id]).with_context(allowed_company_ids=company.ids, mail_create_nosubscribe=True, tracking_disable=True)

    def _invoice_vals(self, data, move_type, amount, currency=None, partner=None, product=None):
        company = data['company']
        is_sale = move_type.startswith('out_')
        partner = partner or (self.customers if is_sale else self.vendors)[company.id]
        product = product or self.products[company.id]
        return {
            'company_id': company.id, 'move_type': move_type,
            'partner_id': partner.id, 'currency_id': (currency or company.currency_id).id,
            'journal_id': data['default_journal_sale' if is_sale else 'default_journal_purchase'].id,
            'invoice_date': self.today, 'fiscal_control': False,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'name': 'QA ledger line',
                'account_id': data['default_account_revenue' if is_sale else 'default_account_expense'].id,
                'quantity': 1, 'price_unit': amount, 'tax_ids': [Command.clear()]})],
        }

    def _posted(self, data, move_type, amount, currency=None):
        move = self._moves(data).create(self._invoice_vals(data, move_type, amount, currency))
        move.action_post()
        self.assertEqual(move.state, 'posted')
        self.assertEqual(move.company_id, data['company'])
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0, places=2)
        return move

    def test_posted_ledgers_currency_credit_and_reconciliation(self):
        invoices, bills = {}, {}
        for pos, data in enumerate(self.data):
            company = data['company']
            self.assertEqual(company.currency_id, self.usd if pos == 3 else self.hnl)
            # USD invoice and refund: synthetic rate differs for each HNL
            # ledger, while KLAM's fictional base currency is USD.
            expected_rate = 1 if pos == 3 else 25 + pos
            invoice = self._posted(data, 'out_invoice', 100, self.usd)
            credit = self._posted(data, 'out_refund', 20, self.usd)
            bill = self._posted(data, 'in_invoice', 50 + pos)
            self.assertEqual(invoice.currency_id, self.usd)
            self.assertEqual(credit.currency_id, self.usd)
            self.assertEqual(bill.currency_id, company.currency_id)
            self.assertAlmostEqual(invoice.amount_total_signed, 100 * expected_rate, places=2)
            self.assertAlmostEqual(credit.amount_total_signed, -20 * expected_rate, places=2)
            self.assertAlmostEqual(abs(bill.amount_total_signed), 50 + pos, places=2)
            receivable = (invoice.line_ids | credit.line_ids).filtered(
                lambda l: l.account_id.account_type == 'asset_receivable')
            self.assertEqual(len(receivable), 2)
            receivable.reconcile()
            self.assertAlmostEqual(invoice.amount_residual, 80, places=2)
            self.assertAlmostEqual(invoice.amount_residual_signed, 80 * expected_rate, places=2)
            self.assertAlmostEqual(credit.amount_residual, 0, places=2)
            self.assertEqual(receivable.company_id, company)
            invoices[company.id] = invoice
            bills[company.id] = bill
        for data in self.data:
            company = data['company']
            moves = self._moves(data)
            all_ids = [move.id for move in list(invoices.values()) + list(bills.values())]
            self.assertEqual(set(moves.search([('id', 'in', all_ids)]).ids),
                             {invoices[company.id].id, bills[company.id].id})
            for other, invoice in invoices.items():
                if other == company.id:
                    continue
                with self.assertRaises(AccessError), self.cr.savepoint():
                    moves.browse(invoice.id).read(['amount_total', 'company_id'])
                with self.assertRaises(AccessError), self.cr.savepoint():
                    moves.env['account.move.line'].browse(invoice.sudo().line_ids[0].id).read(['balance'])

    def test_invoice_and_bill_foreign_reference_rejected(self):
        for index, data in enumerate(self.data):
            company = data['company']
            foreign = self.data[(index + 1) % len(self.data)]['company']
            for move_type, partner in (('out_invoice', self.customers[foreign.id]),
                                       ('in_invoice', self.vendors[foreign.id])):
                moves = self._moves(data)
                vals = self._invoice_vals(data, move_type, 100, partner=partner)
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign accounting partner'), self.cr.savepoint():
                    moves.create(vals)
                vals = self._invoice_vals(data, move_type, 100, product=self.products[foreign.id])
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign accounting product'), self.cr.savepoint():
                    moves.create(vals)
                own = moves.create(self._invoice_vals(data, move_type, 100))
                self.assertEqual(own.state, 'draft')
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign accounting partner write'), self.cr.savepoint():
                    own.write({'partner_id': partner.id})
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign accounting product write'), self.cr.savepoint():
                    own.invoice_line_ids.write({'product_id': self.products[foreign.id].id})
                self.assertEqual(own.company_id, company)
                self.assertEqual(own.invoice_line_ids.product_id, self.products[company.id])


    def test_draft_invoice_rejects_direct_foreign_custom_price_ids(self):
        discount = self.env['lista.precios.tipo.descuento'].sudo().create({
            'name': 'QA Invoice Price', 'descuento': 0})
        rates = {}
        for data in self.data:
            company = data['company']
            rates[company.id] = self.env['lista.precios.producto'].sudo().create({
                'name': discount.id, 'product_id': self.products[company.id].product_tmpl_id.id,
                'precio': 100})
        for index, data in enumerate(self.data):
            company = data['company']
            other = self.data[(index + 1) % len(self.data)]['company']
            moves = self._moves(data)
            own, foreign = rates[company.id], rates[other.id]
            vals = self._invoice_vals(data, 'out_invoice', 100)
            vals['invoice_line_ids'][0][2].update({'precio_id': own.id, 'precio_ids': own.id})
            move = moves.create(vals)
            line = move.invoice_line_ids
            self.assertEqual(move.state, 'draft')
            self.assertEqual(line.precio_id, own)
            self.assertEqual(line.precio_ids, own)
            for field in ('precio_id', 'precio_ids'):
                with self.subTest(company=company.id, field=field, operation='create'):
                    bad = self._invoice_vals(data, 'out_invoice', 100)
                    bad['invoice_line_ids'][0][2].update({'precio_id': own.id, 'precio_ids': own.id, field: foreign.id})
                    with self.cr.savepoint(), self.assertRaises((AccessError, UserError, ValidationError)):
                        moves.create(bad)
                with self.subTest(company=company.id, field=field, operation='write'):
                    with self.cr.savepoint(), self.assertRaises((AccessError, UserError, ValidationError)):
                        line.write({field: foreign.id})
                self.assertEqual(line.sudo()[field], own)
            self.assertEqual(move.state, 'draft')
            self.assertEqual(line.price_unit, 100)
