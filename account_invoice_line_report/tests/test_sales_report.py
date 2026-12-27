from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticSoldProductReport(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other_data = cls.setup_other_company(name='Synthetic report second company')
        cls.own = cls.company_data['company']
        cls.other = cls.other_data['company']
        cls.env.user.sudo().write({'company_ids': [Command.link(cls.other.id)]})
        for xmlid in ('sar.sar_fiscal_seq_user', 'fields_megatk.factura_credito_manager',
                      'precios_megatk.usuario_lista_precio_megatk'):
            role = cls.env.ref(xmlid, raise_if_not_found=False)
            if role:
                cls.env.user.sudo().write({'group_ids': [Command.link(role.id)]})
        cls.reader = new_test_user(cls.env, login='synthetic_sold_report_reader',
            groups='account.group_account_user,base.group_allow_export',
            company_id=cls.own.id, company_ids=[Command.set(cls.own.ids)])
        cls.no_export_reader = new_test_user(cls.env, login='synthetic_sold_report_no_export',
            groups='account.group_account_user',
            company_id=cls.own.id, company_ids=[Command.set(cls.own.ids)])
        cls.manager = new_test_user(cls.env, login='synthetic_sold_report_manager',
            groups='account.group_account_manager',
            company_id=cls.own.id, company_ids=[Command.set(cls.own.ids)])

    def _invoice(self, data=None, move_type='out_invoice', post=True):
        data = data or self.company_data
        company = data['company']
        Partner = self.env['res.partner'].with_company(company)
        customer = Partner.create({
            'name': 'Synthetic sold product customer', 'company_id': company.id,
            'property_account_receivable_id': data['default_account_receivable'].id,
            'property_account_payable_id': data['default_account_payable'].id,
        })
        invoice = self.env['account.move'].with_company(company).create({
            'company_id': company.id, 'move_type': move_type, 'partner_id': customer.id,
            'journal_id': data['default_journal_sale'].id, 'invoice_date': fields.Date.today(),
            'invoice_payment_term_id': self.pay_terms_a.id,
            'invoice_line_ids': [Command.create({
                'product_id': self.product_a.id, 'name': 'Synthetic sold line',
                'account_id': data['default_account_revenue'].id,
                'quantity': qty, 'price_unit': 100, 'tax_ids': [Command.clear()],
            }) for qty in (2, 3)],
        })
        if post:
            invoice.action_post()
        return invoice

    def test_quantities_refunds_line_identity_and_distinct_net_metric(self):
        invoice = self._invoice()
        credit = self._invoice(move_type='out_refund')
        Report = self.env['account.move.report.line']
        sales = Report.search([('invoice_origin', '=', invoice.id)])
        returns = Report.search([('invoice_origin', '=', credit.id)])
        self.assertEqual(set(sales.ids), set(invoice.invoice_line_ids.ids))
        self.assertEqual(set(returns.ids), set(credit.invoice_line_ids.ids))
        self.assertAlmostEqual(sum(sales.mapped('product_qty')), 5)
        self.assertAlmostEqual(sum(returns.mapped('product_qty')), -5)
        self.assertAlmostEqual(sum(sales.mapped('price_total')), 500)
        # Explicitly preserve old positive gross refund column; net is separate.
        self.assertAlmostEqual(sum(returns.mapped('price_total')), 500)
        self.assertAlmostEqual(sum((sales | returns).mapped('net_price_total')), 0)
        self.assertAlmostEqual(sum(sales.mapped('amount_residual')), invoice.amount_residual_signed)
        self.assertEqual(sales.account_line_id, self.company_data['default_account_revenue'])
        self.assertTrue(all(row.payment_term_id == self.pay_terms_a for row in sales))
        self.assertTrue(all(row.price_average == 100 for row in sales))
        self.assertTrue(all(row.state == 'posted' for row in sales))

    def test_company_boundary_on_search_read_and_export(self):
        same = self._invoice()
        foreign = self._invoice(data=self.other_data)
        Model = self.env['account.move.report.line'].with_user(self.reader).with_context(
            allowed_company_ids=self.own.ids)
        self.assertTrue(Model.search([('invoice_origin', '=', same.id)]))
        self.assertFalse(Model.search([('invoice_origin', '=', foreign.id)]))
        own_line = Model.browse(same.invoice_line_ids[0].id)
        self.assertEqual(own_line.read(['number'])[0]['number'], same.name)
        in_scope = own_line.export_data(['number', 'product_qty'])
        self.assertIn(same.name, str(in_scope))
        out_of_scope = Model.browse(foreign.invoice_line_ids[0].id)
        # Reject direct foreign and mixed-ID reads, including after a
        # previous own-company read and export have warmed the cache.
        for forbidden in (out_of_scope, own_line | out_of_scope):
            with self.assertRaises((AccessError, MissingError)), self.cr.savepoint():
                forbidden.read(['number', 'product_qty'])
        try:
            result = out_of_scope.export_data(['number', 'product_qty'])
        except (AccessError, MissingError):
            pass
        else:
            self.assertFalse(result.get('datas'), 'A forbidden ID must not export a row')
        with self.assertRaises((AccessError, MissingError)), self.cr.savepoint():
            out_of_scope.read(['number'])

    def test_reader_without_export_permission_cannot_export_own_company(self):
        invoice = self._invoice()
        model = self.env['account.move.report.line'].with_user(self.no_export_reader).with_context(
            allowed_company_ids=self.own.ids)
        row = model.browse(invoice.invoice_line_ids[0].id)
        self.assertEqual(row.read(['number'])[0]['number'], invoice.name)
        self.assertFalse(self.no_export_reader.has_group('base.group_allow_export'))
        with self.assertRaises(UserError), self.cr.savepoint():
            row.export_data(['number', 'product_qty'])

    def test_manager_cannot_mutate_report_rows(self):
        invoice = self._invoice()
        row = self.env['account.move.report.line'].with_user(self.manager).browse(invoice.invoice_line_ids[0].id)
        self.assertTrue(row.read(['number']))
        with self.assertRaises(AccessError), self.cr.savepoint():
            row.write({'price_total': 0})
        with self.assertRaises(AccessError), self.cr.savepoint():
            row.unlink()
