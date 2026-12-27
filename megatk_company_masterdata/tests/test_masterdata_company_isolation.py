from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestMasterDataCompanyIsolation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.companies = cls.env.company
        for name in ('QA Meditek', 'QA Lenka', 'QA Klam'):
            cls.companies |= cls.env['res.company'].create({'name': name})
        cls.users, cls.customers, cls.vendors, cls.products = {}, {}, {}, {}
        for company in cls.companies:
            cls.users[company.id] = new_test_user(cls.env, login='qa_master_%s' % company.id,
                groups='base.group_user,base.group_partner_manager,product.group_product_manager',
                company_id=company.id, company_ids=[Command.set(company.ids)])
            partners = cls.env['res.partner'].with_company(company)
            cls.customers[company.id] = partners.create({'name': 'QA Customer %s' % company.id,
                'company_id': company.id, 'customer_rank': 1})
            cls.vendors[company.id] = partners.create({'name': 'QA Vendor %s' % company.id,
                'company_id': company.id, 'supplier_rank': 1})
            cls.products[company.id] = cls.env['product.template'].with_company(company).create({
                'name': 'QA Product %s' % company.id, 'company_id': company.id,
                'sale_ok': True, 'purchase_ok': True})
        cls.shared_customer = cls.env['res.partner'].create({'name': 'QA Shared Customer', 'company_id': False, 'customer_rank': 1})
        cls.shared_vendor = cls.env['res.partner'].create({'name': 'QA Shared Vendor', 'company_id': False, 'supplier_rank': 1})
        cls.shared_product = cls.env['product.template'].create({'name': 'QA Shared Product', 'company_id': False, 'sale_ok': True, 'purchase_ok': True})
        cls.companies.write({'megatk_strict_masterdata': True})

    def _as(self, record, company):
        return record.with_user(self.users[company.id]).with_context(allowed_company_ids=company.ids)

    def _assert_isolated(self, records_by_company):
        all_records = next(iter(records_by_company.values())).browse()
        for record in records_by_company.values():
            all_records |= record
        for company in self.companies:
            own = records_by_company[company.id]
            model = self._as(own.browse(), company)
            visible = model.search([('id', 'in', all_records.ids)])
            self.assertEqual(visible.ids, own.ids, 'Search mixes records across companies')
            self.assertEqual(self._as(own, company).read(['name'])[0]['id'], own.id)
            for other in all_records - own:
                with self.assertRaises(AccessError):
                    self._as(other, company).read(['name'])

    def test_explicit_company_customers(self):
        self._assert_isolated(self.customers)

    def test_explicit_company_vendors(self):
        self._assert_isolated(self.vendors)

    def test_explicit_company_products_and_variants(self):
        self._assert_isolated(self.products)
        self._assert_isolated({key: record.product_variant_id for key, record in self.products.items()})

    def test_new_masterdata_defaults_to_current_company(self):
        for company in self.companies:
            partner = self._as(self.env['res.partner'], company).create({'name': 'QA New Company Partner', 'customer_rank': 1})
            product = self._as(self.env['product.template'], company).create({'name': 'QA New Company Product'})
            self.assertEqual(partner.company_id, company, 'New customer must not become shared')
            self.assertEqual(product.company_id, company, 'New product must not become shared')

    def test_unassigned_business_records_are_not_available_to_other_companies(self):
        # Deliberate acceptance test: global historical business records must
        # be classified before strict separation can be enabled in production.
        # Do not modify or silently assign these records to a guessed company.
        for company in self.companies:
            for rec in (self.shared_customer, self.shared_vendor, self.shared_product):
                model = self._as(rec.browse(), company)
                self.assertFalse(model.search([('id', '=', rec.id)]),
                    'Unassigned business record is exposed to an unrelated company')


    def test_approved_shared_technical_records_remain_visible(self):
        self.shared_customer.sudo().write({'megatk_shared_technical': True})
        self.shared_product.sudo().write({'megatk_shared_technical': True})
        for company in self.companies:
            for rec in (self.shared_customer, self.shared_product):
                self.assertEqual(self._as(rec.browse(), company).search([('id', '=', rec.id)]).ids, rec.ids)

    def test_strict_switch_off_preserves_legacy_shared_access(self):
        company = self.companies[0]
        company.write({'megatk_strict_masterdata': False})
        for rec in (self.shared_vendor, self.shared_product):
            self.assertEqual(self._as(rec.browse(), company).search([('id', '=', rec.id)]).ids, rec.ids)

    def test_sales_and_purchase_selectors_respect_active_company(self):
        template_ids = [p.id for p in self.products.values()]
        customer_ids = [p.id for p in self.customers.values()]
        vendor_ids = [p.id for p in self.vendors.values()]
        for company in self.companies:
            partners = self._as(self.env['res.partner'], company)
            products = self._as(self.env['product.product'], company)
            own_product = self.products[company.id].product_variant_id
            self.assertEqual([item[0] for item in partners.name_search('QA Customer', [('id', 'in', customer_ids), ('customer_rank', '>', 0)])], self.customers[company.id].ids)
            self.assertEqual([item[0] for item in partners.name_search('QA Vendor', [('id', 'in', vendor_ids), ('supplier_rank', '>', 0)])], self.vendors[company.id].ids)
            for field in ('sale_ok', 'purchase_ok'):
                self.assertEqual([item[0] for item in products.name_search('QA Product', [('product_tmpl_id', 'in', template_ids), (field, '=', True)])], own_product.ids)

    def test_explicit_cross_company_create_and_reassignment_are_rejected(self):
        for company in self.companies:
            other = (self.companies - company)[0]
            for model, record in [('res.partner', self.customers[company.id]), ('product.template', self.products[company.id])]:
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Cross-company create: %s' % model), self.cr.savepoint():
                    self._as(self.env[model], company).create({'name': 'QA Forbidden create', 'company_id': other.id})
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Cross-company reassignment: %s' % model), self.cr.savepoint():
                    self._as(record, company).write({'company_id': other.id})
                with self.assertRaises((AccessError, UserError, ValidationError), msg='Removing ownership: %s' % model), self.cr.savepoint():
                    self._as(record, company).write({'company_id': False})
                self.assertEqual(record.company_id, company)

    def test_authorized_switch_does_not_merge_master_records(self):
        first, second = self.companies[:2]
        user = new_test_user(self.env, login='qa_master_switch', groups='base.group_user,base.group_partner_manager,product.group_product_manager', company_id=first.id, company_ids=[Command.set((first | second).ids)])
        for company, other in ((first, second), (second, first)):
            for records in (self.customers, self.vendors, self.products):
                own, foreign = records[company.id], records[other.id]
                scoped = own.browse().with_user(user).with_context(allowed_company_ids=[company.id, other.id])
                self.assertEqual(scoped.search([('id', 'in', (own | foreign).ids)]).ids, own.ids)

    def test_stock_quant_and_warehouse_do_not_mix_companies(self):
        warehouse_ids, quants = [], {}
        for company in self.companies:
            warehouse = self.env['stock.warehouse'].sudo().with_company(company).search([('company_id', '=', company.id)], limit=1)
            if not warehouse:
                warehouse = self.env['stock.warehouse'].sudo().with_company(company).create({'name': 'QA Local warehouse %s' % company.id, 'code': ('Q%04d' % company.id)[-5:], 'company_id': company.id})
            warehouse_ids.extend(warehouse.ids)
            product = self.products[company.id].product_variant_id
            product.write({'is_storable': True})
            quant_model = self.env['stock.quant'].sudo().with_company(company)
            quant_model._update_available_quantity(product, warehouse.lot_stock_id, 2)
            quants[company.id] = quant_model.search([('product_id', '=', product.id), ('location_id', '=', warehouse.lot_stock_id.id)])
            self.assertTrue(quants[company.id])
            self.users[company.id].sudo().write({'group_ids': [Command.link(self.env.ref('stock.group_stock_user').id)]})
        quant_ids = [q.id for q in quants.values()]
        for company in self.companies:
            warehouses = self._as(self.env['stock.warehouse'], company).search([('id', 'in', warehouse_ids)])
            self.assertEqual(warehouses.company_id, company)
            visible = self._as(self.env['stock.quant'], company).search([('id', 'in', quant_ids)])
            self.assertEqual(visible.ids, quants[company.id].ids)
            self.assertEqual(visible.quantity, 2)

    def test_variant_write_cannot_change_ownership(self):
        company = self.companies[0]
        variant = self._as(self.products[company.id].product_variant_id, company)
        for target in (self.companies[1].id, False):
            with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                variant.write({'company_id': target})
        self.assertEqual(variant.company_id, company)
