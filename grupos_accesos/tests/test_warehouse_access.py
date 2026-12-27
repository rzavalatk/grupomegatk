from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestParallelWarehouseAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other = cls.env['res.company'].create({
            'name': 'Synthetic independent warehouse company',
            'currency_id': cls.company.currency_id.id,
        })
        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.company.id)], limit=1)
        cls.other_warehouse = cls.env['stock.warehouse'].sudo().search([
            ('company_id', '=', cls.other.id)], limit=1)
        if not cls.other_warehouse:
            cls.other_warehouse = cls.env['stock.warehouse'].sudo().with_company(cls.other).create({
                'name': 'Synthetic other warehouse', 'code': 'LQA02', 'company_id': cls.other.id})
        cls.user = new_test_user(cls.env, login='synthetic_restricted_warehouse_user',
            groups='sales_team.group_sale_manager,stock.group_stock_manager,grupos_accesos.group_invoice_by_warehouse',
            company_id=cls.company.id, company_ids=[Command.set((cls.company | cls.other).ids)])
        price_role = cls.env.ref('precios_megatk.usuario_lista_precio_megatk', raise_if_not_found=False)
        if price_role:
            cls.user.sudo().write({'group_ids': [Command.link(price_role.id)]})
        cls.preparer = new_test_user(cls.env, login='synthetic_delivery_preparer',
            groups='stock.group_stock_manager,grupos_accesos.group_edit_delivery_operations',
            company_id=cls.other.id, company_ids=[Command.set(cls.other.ids)])
        cls.user.sudo().with_company(cls.company).property_warehouse_id = cls.warehouse
        cls.user.sudo().with_company(cls.other).property_warehouse_id = cls.other_warehouse
        cls.partner = cls.env['res.partner'].create({'name': 'Synthetic warehouse customer'})
        cls.product = cls.env['product.product'].create({
            'name': 'Synthetic warehouse product', 'is_storable': True})
        for name in ('group_inventory_adjustments_access', 'group_inventory_scrap_access',
                     'group_edit_delivery_operations'):
            cls.env.ref('grupos_accesos.' + name).restriction_company_ids = [Command.set(cls.other.ids)]

    def _as_operator(self, model):
        return model.with_user(self.user).with_context(
            allowed_company_ids=[self.company.id, self.other.id])

    def test_company_specific_default_and_explicit_list(self):
        service = self._as_operator(self.env['account.move'])
        self.assertEqual(service._get_user_allowed_warehouses(self.user, self.company), self.warehouse)
        self.assertEqual(service._get_user_allowed_warehouses(self.user, self.other), self.other_warehouse)
        self.user.sudo().allowed_invoice_warehouse_ids = [Command.set(self.warehouse.ids)]
        self.assertEqual(service._get_user_allowed_warehouses(self.user, self.company), self.warehouse)
        self.assertFalse(service._get_user_allowed_warehouses(self.user, self.other))
        self.assertEqual(self.user.sudo().with_company(self.other).property_warehouse_id, self.other_warehouse)

    def test_draft_quote_copy_allowed_warehouse_and_currency(self):
        self.user.sudo().allowed_invoice_warehouse_ids = [Command.set(self.warehouse.ids)]
        usd = self.env.ref('base.USD')
        usd.active = True
        pricelist = self.env['product.pricelist'].create({
            'name': 'Synthetic USD quote', 'currency_id': usd.id, 'company_id': self.company.id})
        orders = self._as_operator(self.env['sale.order'])
        quote = orders.create({
            'partner_id': self.partner.id, 'company_id': self.company.id,
            'warehouse_id': self.warehouse.id, 'pricelist_id': pricelist.id,
            'order_line': [Command.create({'product_id': self.product.id,
                'product_uom_qty': 2, 'price_unit': 100, 'discount': 10})]})
        copy = quote.copy()
        self.assertEqual(copy.state, 'draft')
        self.assertEqual(copy.warehouse_id, self.warehouse)
        self.assertEqual(copy.currency_id, usd)
        self.assertAlmostEqual(copy.order_line.price_unit, 100)
        self.assertAlmostEqual(copy.order_line.discount, 10)
        with self.assertRaises(UserError), self.cr.savepoint():
            orders.with_company(self.other).create({
                'partner_id': self.partner.id, 'company_id': self.other.id,
                'warehouse_id': self.other_warehouse.id})
        self.assertEqual(self.user.sudo().with_company(self.other).property_warehouse_id, self.other_warehouse)

    def test_delivery_write_context_cannot_override_company_restriction(self):
        picking = self.env['stock.picking'].sudo().with_company(self.other).create({
            'picking_type_id': self.other_warehouse.out_type_id.id,
            'location_id': self.other_warehouse.lot_stock_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'company_id': self.other.id,
        })
        for context in ({}, {'allow_delivery_validation_write': True}):
            with self.assertRaises(UserError), self.cr.savepoint():
                self._as_operator(picking).with_context(**context).write({'origin': 'Forbidden edit'})
        self.assertNotEqual(picking.origin, 'Forbidden edit')

    def test_scrap_and_quant_check_target_company(self):
        move = self.env['stock.move'].sudo().with_company(self.other).create({
            'product_id': self.product.id, 'uom_id': self.product.uom_id.id,
            'product_uom_qty': 1, 'company_id': self.other.id,
            'location_id': self.other_warehouse.lot_stock_id.id,
            'location_dest_id': self.other.scrap_location_id.id,
        })
        with self.assertRaises(AccessError), self.cr.savepoint():
            self._as_operator(move).action_scrap()
        self.assertFalse(move.is_scrap)
        quant = self.env['stock.quant'].sudo().with_company(self.other).create({
            'product_id': self.product.id, 'location_id': self.other_warehouse.lot_stock_id.id})
        with self.assertRaises(AccessError), self.cr.savepoint():
            self._as_operator(quant).action_apply_inventory()

    def test_restricted_operator_can_validate_prepared_delivery(self):
        picking = self.env['stock.picking'].sudo().with_company(self.other).create({
            'picking_type_id': self.other_warehouse.out_type_id.id,
            'location_id': self.other_warehouse.lot_stock_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'company_id': self.other.id,
        })
        self.env['stock.quant'].sudo().with_company(self.other)._update_available_quantity(
            self.product, self.other_warehouse.lot_stock_id, 2)
        move = self.env['stock.move'].sudo().with_company(self.other).create({
            'product_id': self.product.id, 'uom_id': self.product.uom_id.id,
            'product_uom_qty': 1, 'company_id': self.other.id,
            'picking_id': picking.id, 'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
        })
        # Use the explicitly allowed confirm/assign actions, not any direct edit.
        picking = self._as_operator(picking).with_company(self.other)
        picking.action_confirm()
        picking.action_assign()
        move.with_user(self.preparer).with_context(allowed_company_ids=self.other.ids).write({'quantity': 1, 'picked': True})
        result = picking.button_validate()
        if isinstance(result, dict) and isinstance(result.get('context'), dict):
            self.assertNotIn('allow_delivery_validation_write', result['context'])
        self.assertEqual(picking.state, 'done')

    def test_legacy_vendor_config_parameter_list_and_empty(self):
        from json import dumps
        parameter = self.env['ir.config_parameter'].sudo()
        key = 'grupos_accesos.usuarios_vendedores_sin_change_comercial'
        settings = self.env['res.config.settings']
        parameter.set_str(key, dumps([self.user.id, self.preparer.id]))
        self.assertEqual(settings.get_usuarios_vendedores(), [self.user.id, self.preparer.id])
        self.assertEqual(settings.get_values()['usuarios_vendedores'], [Command.set([self.user.id, self.preparer.id])])
        parameter.set_str(key, '[]')
        self.assertEqual(settings.get_usuarios_vendedores(), [])
