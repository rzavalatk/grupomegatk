from odoo import Command
from odoo.exceptions import AccessError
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
