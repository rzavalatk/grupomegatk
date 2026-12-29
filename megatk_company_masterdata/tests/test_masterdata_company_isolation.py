from odoo import Command, fields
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
        user = new_test_user(self.env, login='qa_master_switch', groups='base.group_user,base.group_partner_manager,product.group_product_manager', company_id=self.companies[0].id, company_ids=[Command.set(self.companies.ids)])
        for company in self.companies:
            for records in (self.customers, self.vendors, self.products):
                own = records[company.id]
                foreign = own.browse()
                for other in self.companies - company:
                    foreign |= records[other.id]
                scoped = own.browse().with_user(user).with_context(allowed_company_ids=[company.id] + (self.companies - company).ids)
                self.assertEqual(scoped.search([('id', 'in', (own | foreign).ids)]).ids, own.ids)
                for record in foreign:
                    with self.assertRaises(AccessError):
                        scoped.browse(record.id).read(['name'])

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

    def _order_user(self, company, group):
        # A synthetic operational user, not an administrator or unrestricted test user.
        # Sales representatives require the existing read-only MEGATK
        # price-list role; no production groups or ACLs are changed.
        groups = 'base.group_user,stock.group_stock_user,' + group
        if group == 'sales_team.group_sale_salesman':
            groups += ',precios_megatk.usuario_lista_precio_megatk'
        return new_test_user(self.env, login='qa_order_%s_%s' % (company.id, group.split('.')[-1]),
            groups=groups,
            company_id=company.id, company_ids=[Command.set(company.ids)])

    def test_sale_draft_rejects_foreign_customer_and_product_ids(self):
        for company in self.companies:
            user = self._order_user(company, 'sales_team.group_sale_salesman')
            other = (self.companies - company)[0]
            customer = self.customers[company.id]
            product = self.products[company.id].product_variant_id
            foreign_customer = self.customers[other.id]
            foreign_product = self.products[other.id].product_variant_id
            orders = self.env['sale.order'].with_user(user).with_context(allowed_company_ids=company.ids)
            self.assertFalse(orders.env.su)
            self.assertTrue(orders.env.user._is_internal())
            self.assertTrue(orders.env.company.sudo().megatk_strict_masterdata)
            self.assertEqual(foreign_customer.company_id, other)
            self.assertFalse(orders.env['res.partner'].search([('id', '=', foreign_customer.id)]))
            order = orders.create({'company_id': company.id, 'partner_id': customer.id,
                'user_id': user.id, 'order_line': [Command.create({'product_id': product.id,
                    'product_uom_qty': 1, 'price_unit': 100})]})
            self.assertEqual(order.state, 'draft')
            self.assertEqual(order.partner_id, customer)
            self.assertEqual(order.order_line.product_id, product)
            with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign sale customer create'), self.cr.savepoint():
                orders.create({'company_id': company.id, 'partner_id': foreign_customer.id, 'user_id': user.id})
            with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign sale line create'), self.cr.savepoint():
                self.env['sale.order.line'].with_user(user).with_context(allowed_company_ids=company.ids).create({
                    'order_id': order.id, 'product_id': foreign_product.id, 'product_uom_qty': 1, 'price_unit': 100})
            with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign sale customer write'), self.cr.savepoint():
                order.write({'partner_id': foreign_customer.id})
            with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                order.order_line.write({'product_id': foreign_product.id})
            self.assertEqual(order.partner_id, customer)
            self.assertEqual(order.order_line.product_id, product)

    def test_purchase_draft_rejects_foreign_vendor_and_product_ids(self):
        for company in self.companies:
            user = self._order_user(company, 'purchase.group_purchase_user')
            other = (self.companies - company)[0]
            vendor = self.vendors[company.id]
            product = self.products[company.id].product_variant_id
            foreign_vendor = self.vendors[other.id]
            foreign_product = self.products[other.id].product_variant_id
            orders = self.env['purchase.order'].with_user(user).with_context(allowed_company_ids=company.ids)
            self.assertFalse(orders.env.su)
            self.assertTrue(orders.env.user._is_internal())
            self.assertTrue(orders.env.company.sudo().megatk_strict_masterdata)
            self.assertEqual(foreign_vendor.company_id, other)
            self.assertFalse(orders.env['res.partner'].search([('id', '=', foreign_vendor.id)]))
            order = orders.create({'company_id': company.id, 'partner_id': vendor.id,
                'currency_id': company.currency_id.id,
                'order_line': [Command.create({'product_id': product.id,
                    'name': product.name, 'product_qty': 1, 'uom_id': product.uom_id.id,
                    'price_unit': 50, 'date_planned': fields.Datetime.now()})]})
            self.assertEqual(order.state, 'draft')
            self.assertEqual(order.partner_id, vendor)
            self.assertEqual(order.order_line.product_id, product)
            with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign purchase vendor create'), self.cr.savepoint():
                orders.create({'company_id': company.id, 'partner_id': foreign_vendor.id, 'currency_id': company.currency_id.id})
            with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign purchase line create'), self.cr.savepoint():
                self.env['purchase.order.line'].with_user(user).with_context(allowed_company_ids=company.ids).create({
                    'order_id': order.id, 'product_id': foreign_product.id, 'name': 'QA foreign product',
                    'product_qty': 1, 'uom_id': product.uom_id.id, 'price_unit': 50, 'date_planned': fields.Datetime.now()})
            with self.assertRaises((AccessError, UserError, ValidationError), msg='Foreign purchase vendor write'), self.cr.savepoint():
                order.write({'partner_id': foreign_vendor.id})
            with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                order.order_line.write({'product_id': foreign_product.id})
            self.assertEqual(order.partner_id, vendor)
            self.assertEqual(order.order_line.product_id, product)

    def test_supplier_price_lists_follow_active_company(self):
        # Vendor prices, lead times and references must follow the active company,
        # including a manager explicitly authorized for all four companies.
        user = new_test_user(self.env, login='qa_supplier_pricelist_switch',
            groups='base.group_user,base.group_partner_manager,product.group_product_manager,purchase.group_purchase_manager',
            company_id=self.companies[0].id, company_ids=[Command.set(self.companies.ids)])
        supplier_model = self.env['product.supplierinfo']
        prices = {}
        for company in self.companies:
            model = supplier_model.with_user(user).with_context(allowed_company_ids=[company.id] + (self.companies - company).ids)
            self.assertFalse(model.env.su)
            prices[company.id] = model.create({'company_id': company.id,
                'partner_id': self.vendors[company.id].id,
                'product_tmpl_id': self.products[company.id].id,
                'price': 25 + company.id, 'min_qty': 1, 'delay': 3})
            self.assertEqual(prices[company.id].company_id, company)
            self.assertEqual(prices[company.id].price, 25 + company.id)
        all_ids = [rec.id for rec in prices.values()]
        for company in self.companies:
            other = (self.companies - company)[0]
            model = supplier_model.with_user(user).with_context(allowed_company_ids=[company.id] + (self.companies - company).ids)
            own = model.browse(prices[company.id].id)
            foreign = model.browse(prices[other.id].id)
            with self.subTest(company=company.id, operation='search'):
                self.assertEqual(model.search([('id', 'in', all_ids)]).ids, own.ids)
            with self.subTest(company=company.id, operation='read'):
                with self.assertRaises(AccessError):
                    foreign.read(['price', 'delay'])
            base = {'company_id': company.id, 'partner_id': self.vendors[company.id].id,
                'product_tmpl_id': self.products[company.id].id, 'price': 99, 'min_qty': 1, 'delay': 3}
            for field, value in (('partner_id', self.vendors[other.id].id),
                    ('product_tmpl_id', self.products[other.id].id),
                    ('product_id', self.products[other.id].product_variant_id.id),
                    ('company_id', False), ('company_id', other.id)):
                with self.subTest(company=company.id, operation='create', field=field, value=value):
                    with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                        model.create(dict(base, **{field: value}))
                with self.subTest(company=company.id, operation='write', field=field, value=value):
                    with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                        own.write({field: value})
            with self.subTest(company=company.id, operation='legitimate price edit'):
                own.write({'price': 35 + company.id})
                self.assertEqual(own.price, 35 + company.id)
                self.assertEqual(own.company_id, company)
                self.assertEqual(own.partner_id, self.vendors[company.id])
                self.assertEqual(own.product_tmpl_id, self.products[company.id])

    def test_supplier_prices_legacy_ownership_requires_classification(self):
        company, other = self.companies[:2]
        model = self.env['product.supplierinfo']
        # Simulate existing legacy metadata; never change production history.
        shared = model.sudo().create({'company_id': False, 'partner_id': self.vendors[company.id].id,
            'product_tmpl_id': self.products[company.id].id, 'price': 11})
        foreign_link = model.sudo().create({'company_id': company.id, 'partner_id': self.vendors[other.id].id,
            'product_tmpl_id': self.products[company.id].id, 'price': 22})
        user = new_test_user(self.env, login='qa_supplier_legacy',
            groups='base.group_user,base.group_partner_manager,product.group_product_manager,purchase.group_purchase_manager',
            company_id=company.id, company_ids=[Command.set(self.companies.ids)])
        scoped = model.with_user(user).with_context(allowed_company_ids=[company.id] + (self.companies - company).ids)
        self.assertFalse(scoped.search([('id', 'in', (shared | foreign_link).ids)]))
        for record in (shared, foreign_link):
            with self.assertRaises(AccessError):
                scoped.browse(record.id).read(['price'])
            with self.assertRaises(AccessError), self.cr.savepoint():
                scoped.browse(record.id).write({'price': 99})
        self.assertFalse(shared.company_id)
        self.assertEqual(shared.price, 11)
        self.assertEqual(foreign_link.partner_id, self.vendors[other.id])
        self.assertEqual(foreign_link.price, 22)
        # A normal create without an explicit company belongs to the active one.
        own = scoped.create({'partner_id': self.vendors[company.id].id,
            'product_id': self.products[company.id].product_variant_id.id, 'price': 33})
        self.assertEqual(own.company_id, company)
        self.assertEqual(own.product_tmpl_id, self.products[company.id])
        # Keep old behavior when the feature is not enabled; legacy data remains intact.
        company.write({'megatk_strict_masterdata': False})
        self.assertEqual(scoped.search([('id', '=', shared.id)]).ids, shared.ids)

    def test_contact_hierarchy_respects_active_company(self):
        # A manager with all four companies enabled must not link delivery,
        # invoice or ordinary contacts to a foreign or unclassified parent.
        manager = new_test_user(self.env, login='qa_contact_hierarchy',
            groups='base.group_user,base.group_partner_manager',
            company_id=self.companies[0].id, company_ids=[Command.set(self.companies.ids)])
        parents = {c.id: self.env['res.partner'].sudo().with_company(c).create({
            'name': 'QA Company Parent %s' % c.id, 'is_company': True, 'company_id': c.id,
        }) for c in self.companies}
        legacy = self.env['res.partner'].sudo().create({'name': 'QA Unclassified Parent',
            'is_company': True, 'company_id': False})
        for company in self.companies:
            model = self.env['res.partner'].with_user(manager).with_context(
                allowed_company_ids=[company.id] + (self.companies - company).ids)
            own = parents[company.id]
            child = model.create({'name': 'QA Delivery Contact', 'type': 'delivery', 'parent_id': own.id})
            self.assertEqual(child.company_id, company)
            self.assertEqual(child.parent_id, own)
            foreign = parents[(self.companies - company)[0].id]
            for parent in (foreign, legacy):
                for values in ({}, {'company_id': company.id}):
                    with self.subTest(company=company.id, parent=parent.id, values=values):
                        with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                            model.create({'name': 'QA Forbidden Child', 'type': 'invoice',
                                          'parent_id': parent.id, **values})
                with self.subTest(company=company.id, parent=parent.id, operation='context default create'):
                    with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                        model.with_context(default_parent_id=parent.id).create({
                            'name': 'QA Forbidden Default Child', 'type': 'invoice',
                            'company_id': company.id})
                with self.subTest(company=company.id, parent=parent.id, operation='write'):
                    with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
                        child.write({'parent_id': parent.id})
            self.assertEqual(child.parent_id, own)
            self.assertEqual(child.company_id, company)
            child.write({'name': 'QA Updated Delivery Contact'})
            self.assertEqual(child.name, 'QA Updated Delivery Contact')

    def test_legacy_contact_hierarchy_requires_classification(self):
        # Existing inconsistent ownership must be preserved for review but
        # not exposed to the active company's normal contact workflows.
        # Only synthetic fixtures are created, bypassing the opt-in guard.
        manager = new_test_user(self.env, login='qa_legacy_contact_hierarchy',
            groups='base.group_user,base.group_partner_manager',
            company_id=self.companies[0].id, company_ids=[Command.set(self.companies.ids)])
        parents = {c.id: self.env['res.partner'].sudo().with_company(c).create({
            'name': 'QA Legacy Parent %s' % c.id, 'is_company': True, 'company_id': c.id,
        }) for c in self.companies}
        legacy = self.env['res.partner'].sudo().create({'name': 'QA Unclassified Parent Legacy',
            'is_company': True, 'company_id': False})
        approved = self.env['res.partner'].sudo().create({'name': 'QA Approved Technical Parent',
            'is_company': True, 'company_id': False, 'megatk_shared_technical': True})
        for company in self.companies:
            model = self.env['res.partner'].with_user(manager).with_context(
                allowed_company_ids=[company.id] + (self.companies - company).ids)
            own = parents[company.id]
            foreign = parents[(self.companies - company)[0].id]
            fixtures = []
            for parent in (own, foreign, legacy, approved):
                child = self.env['res.partner'].sudo().with_company(company).create({
                    'name': 'QA Historical Address', 'type': 'invoice', 'company_id': company.id,
                    'parent_id': parent.id})
                self.assertEqual(child.company_id, company)
                self.assertEqual(child.parent_id, parent)
                fixtures.append(child)
            for child, parent in zip(fixtures, (own, foreign, legacy, approved)):
                visible = parent in (own, approved)
                with self.subTest(company=company.id, parent=parent.id):
                    self.assertEqual(bool(model.search([('id', '=', child.id)])), visible)
                with self.subTest(company=company.id, parent=parent.id, operation='read'):
                    if visible:
                        self.assertEqual(model.browse(child.id).read(['name'])[0]['id'], child.id)
                    else:
                        with self.assertRaises(AccessError):
                            model.browse(child.id).read(['name'])
                if not visible:
                    with self.subTest(company=company.id, parent=parent.id, operation='write'):
                        with self.assertRaises(AccessError), self.cr.savepoint():
                            model.browse(child.id).write({'name': 'QA Forbidden Modification'})
                self.assertEqual(child.sudo().company_id, company)
                self.assertEqual(child.sudo().parent_id, parent)
            # Commercial root remains foreign even though the immediate
            # contact is owned by the active company. Do not expose descendants.
            wrong_child = fixtures[1]
            nested = self.env['res.partner'].sudo().with_company(company).create({
                'name': 'QA Historical Nested Contact', 'type': 'contact',
                'company_id': company.id, 'parent_id': wrong_child.id})
            self.assertEqual(nested.company_id, company)
            self.assertEqual(nested.commercial_partner_id, foreign)
            self.assertFalse(model.search([('id', '=', nested.id)]))
            with self.assertRaises(AccessError):
                model.browse(nested.id).read(['name'])
            self.assertEqual(nested.sudo().parent_id, wrong_child)
            # When strict mode is off, original data is still available.
            company.sudo().write({'megatk_strict_masterdata': False})
            self.assertEqual(model.search([('id', '=', wrong_child.id)]).ids, wrong_child.ids)
            company.sudo().write({'megatk_strict_masterdata': True})


    def test_custom_sale_price_catalog_respects_active_company(self):
        # The custom sales-price tables hold independently sensitive discounts,
        # costs and prices. Product ACL alone must not expose those rows.
        user = new_test_user(self.env, login='qa_custom_sale_prices',
            groups='base.group_user,product.group_product_manager,precios_megatk.manager_lista_precio_megatk',
            company_id=self.companies[0].id, company_ids=[Command.set(self.companies.ids)])
        discount = self.env['lista.precios.tipo.descuento'].sudo().create({
            'name': 'QA Synthetic Discount', 'descuento': -5})
        heads, lines, rates = {}, {}, {}
        for company in self.companies:
            heads[company.id] = self.env['lista.precios.megatk'].sudo().with_company(company).create({
                'name': discount.id, 'company_id': company.id, 'descuento': -5})
            lines[company.id] = self.env['lista.precios.megatk.line'].sudo().create({
                'obj_padre': heads[company.id].id, 'product_id': self.products[company.id].id,
                'precio_publico': 100, 'precio_descuento': 95, 'costo': 70})
            rates[company.id] = self.env['lista.precios.producto'].sudo().create({
                'name': discount.id, 'lista_id': heads[company.id].id,
                'product_id': self.products[company.id].id, 'precio': 95, 'descuento': -5})
        for company in self.companies:
            for records, value_field, new_value in (
                    (heads, 'descuento', -7),
                    (lines, 'precio_descuento', 93),
                    (rates, 'precio', 93)):
                own = records[company.id]
                foreign = records[(self.companies - company)[0].id]
                model = own.browse().with_user(user).with_context(
                    allowed_company_ids=[company.id] + (self.companies - company).ids)
                before = foreign.sudo()[value_field]
                with self.subTest(company=company.id, model=model._name, operation='search'):
                    self.assertEqual(model.search([('id', 'in', [r.id for r in records.values()])]).ids, own.ids)
                with self.subTest(company=company.id, model=model._name, operation='read'):
                    with self.assertRaises(AccessError):
                        model.browse(foreign.id).read([value_field])
                with self.subTest(company=company.id, model=model._name, operation='write'):
                    with self.cr.savepoint(), self.assertRaises(AccessError):
                        model.browse(foreign.id).write({value_field: new_value})
                self.assertEqual(foreign.sudo()[value_field], before)
                with self.subTest(company=company.id, model=model._name, operation='own'):
                    self.assertEqual(model.browse(own.id).read([value_field])[0]['id'], own.id)
                    with self.cr.savepoint():
                        model.browse(own.id).write({value_field: new_value})
                        self.assertEqual(model.browse(own.id)[value_field], new_value)
                        model.browse(own.id).write({value_field: before})


    def test_custom_sale_price_references_and_legacy_ownership(self):
        user = new_test_user(self.env, login='qa_custom_price_links',
            groups='base.group_user,product.group_product_manager,precios_megatk.manager_lista_precio_megatk',
            company_id=self.companies[0].id, company_ids=[Command.set(self.companies.ids)])
        discount = self.env['lista.precios.tipo.descuento'].sudo().create({
            'name': 'QA Synthetic Price Links', 'descuento': -5})
        for company in self.companies:
            other = (self.companies - company)[0]
            ctx = dict(allowed_company_ids=[company.id] + (self.companies - company).ids)
            heads = self.env['lista.precios.megatk'].with_user(user).with_context(**ctx)
            lines = self.env['lista.precios.megatk.line'].with_user(user).with_context(**ctx)
            rates = self.env['lista.precios.producto'].with_user(user).with_context(**ctx)
            own = heads.create({'name': discount.id, 'descuento': -5})
            self.assertEqual(own.company_id, company)
            foreign = heads.sudo().create({'name': discount.id, 'company_id': other.id})
            for owner in (other.id, False):
                with self.subTest(company=company.id, owner=owner):
                    with self.cr.savepoint(), self.assertRaises(AccessError):
                        heads.create({'name': discount.id, 'company_id': owner})
                    with self.cr.savepoint(), self.assertRaises(AccessError):
                        own.write({'company_id': owner})
            product, foreign_product = self.products[company.id], self.products[other.id]
            for model, parent_field, values, price_field in (
                    (lines, 'obj_padre', {'precio_descuento': 95}, 'precio_descuento'),
                    (rates, 'lista_id', {'precio': 95, 'name': discount.id}, 'precio')):
                vals = dict(values, **{parent_field: own.id, 'product_id': product.id})
                record = model.create(vals)
                for field, value in ((parent_field, foreign.id), ('product_id', foreign_product.id),
                                      ('product_id', self.shared_product.id)):
                    with self.subTest(company=company.id, model=model._name, field=field, value=value):
                        with self.cr.savepoint(), self.assertRaises(AccessError):
                            model.create(dict(vals, **{field: value}))
                        with self.cr.savepoint(), self.assertRaises(AccessError):
                            record.write({field: value})
                    self.assertEqual(record.sudo()[parent_field], own)
                    self.assertEqual(record.sudo().product_id, product)
                legacy = model.sudo().create(dict(vals, product_id=foreign_product.id))
                self.assertFalse(model.search([('id', '=', legacy.id)]))
                with self.assertRaises(AccessError):
                    model.browse(legacy.id).read([price_field])
                self.assertEqual(legacy.sudo().product_id, foreign_product)
            # Unlinked legacy prices with a clearly owned product can be
            # attributed by that product; unknown shared product stays hidden.
            standalone = rates.sudo().create({'name': discount.id, 'product_id': product.id, 'precio': 96})
            unresolved = rates.sudo().create({'name': discount.id, 'product_id': self.shared_product.id, 'precio': 97})
            self.assertEqual(rates.search([('id', '=', standalone.id)]).ids, standalone.ids)
            self.assertFalse(rates.search([('id', '=', unresolved.id)]))
            company.sudo().write({'megatk_strict_masterdata': False})
            self.assertEqual(rates.search([('id', '=', unresolved.id)]).ids, unresolved.ids)
            company.sudo().write({'megatk_strict_masterdata': True})


    def test_sale_line_rejects_direct_foreign_custom_price_ids(self):
        discount = self.env['lista.precios.tipo.descuento'].sudo().create({
            'name': 'QA Draft Price', 'descuento': 0})
        rates = {}
        for company in self.companies:
            rates[company.id] = self.env['lista.precios.producto'].sudo().create({
                'name': discount.id, 'product_id': self.products[company.id].id, 'precio': 100})
        for company in self.companies:
            user = self._order_user(company, 'sales_team.group_sale_salesman')
            other = (self.companies - company)[0]
            orders = self.env['sale.order'].with_user(user).with_context(allowed_company_ids=company.ids)
            order = orders.create({'company_id': company.id, 'partner_id': self.customers[company.id].id,
                'user_id': user.id})
            lines = orders.env['sale.order.line']
            product = self.products[company.id].product_variant_id
            self.products[company.id].sudo().write({'list_price': 100})
            own = rates[company.id]
            foreign = rates[other.id]
            vals = {'order_id': order.id, 'product_id': product.id, 'product_uom_qty': 1,
                    'price_unit': 100, 'precio_id': own.id, 'precio_ids': own.id}
            line = lines.create(vals)
            self.assertEqual(line.precio_id, own)
            self.assertEqual(line.precio_ids, own)
            for field in ('precio_id', 'precio_ids'):
                with self.subTest(company=company.id, field=field, operation='create'):
                    with self.cr.savepoint(), self.assertRaises((AccessError, UserError, ValidationError)):
                        lines.create(dict(vals, **{field: foreign.id}))
                with self.subTest(company=company.id, field=field, operation='write'):
                    with self.cr.savepoint(), self.assertRaises((AccessError, UserError, ValidationError)):
                        line.write({field: foreign.id})
                self.assertEqual(line.sudo()[field], own)
            self.assertEqual(line.price_unit, 100)
