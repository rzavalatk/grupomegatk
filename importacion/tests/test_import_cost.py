from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticImportCost(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env.user.sudo().write({'group_ids': [Command.link(cls.env.ref('stock.group_stock_manager').id)]})
        cls.user = new_test_user(cls.env, login='synthetic_import_operator',
            groups='stock.group_stock_manager,product.group_product_manager', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.product = cls.env['product.product'].create({
            'name': 'Synthetic import only', 'company_id': cls.company.id,
            'is_storable': True, 'x_costo_real': 0,
        })
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.supplier = cls.env.ref('stock.stock_location_suppliers')

    def _receipt(self):
        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.supplier.id, 'location_dest_id': self.warehouse.lot_stock_id.id,
            'company_id': self.company.id,
        })
        move = self.env['stock.move'].create({
            'product_id': self.product.id, 'uom_id': self.product.uom_id.id,
            'product_uom_qty': 2, 'picking_id': receipt.id,
            'location_id': receipt.location_id.id, 'location_dest_id': receipt.location_dest_id.id,
            'company_id': self.company.id, 'price_unit': 100,
        })
        receipt.action_confirm()
        move.quantity = 2
        move.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        return receipt

    def _import(self, receipt):
        return self.env['import.product.mega'].with_user(self.user).create({
            'date': fields.Date.today(), 'company_id': self.company.id,
            'currency_id': self.company.currency_id.id,
            'stock_pick_ids': [Command.set(receipt.ids)],
            'import_line_id': [Command.create({
                'name': 'Synthetic invoice line', 'product_id': self.product.product_tmpl_id.id,
                'quantity': 2, 'price_unit': 100, 'price_subtotal': 200,
                'price_total': 200, 'price_tax': 0,
            })],
            'import_gsto_id': [Command.create({
                'name': 'Synthetic shipping only', 'amount': 20,
                'currency_id': self.company.currency_id.id,
            })],
        })

    def test_cost_and_reference_only_once(self):
        receipt = self._receipt()
        costing = self._import(receipt)
        costing.validar()
        self.assertEqual(costing.state, 'validado')
        self.assertAlmostEqual(costing.porcentaje, 10)
        self.assertAlmostEqual(self.product.x_costo_real, 110)
        self.assertTrue(receipt.ponderacion)
        self.assertEqual(len(costing.costo_id), 1)
        reference = costing.name
        costing.validar()
        self.assertEqual(costing.name, reference)
        self.assertEqual(len(costing.costo_id), 1)
        duplicate = self._import(receipt)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            duplicate.validar()
        self.assertFalse(duplicate.name)
        self.assertFalse(duplicate.costo_id)
        self.assertAlmostEqual(self.product.x_costo_real, 110)

    def test_zero_total_rejected_without_mutation(self):
        receipt = self._receipt()
        costing = self._import(receipt)
        costing.import_line_id.write({'price_subtotal': 0, 'price_total': 0})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            costing.validar()
        self.assertFalse(costing.sequence_id)
        self.assertFalse(receipt.ponderacion)
        self.assertFalse(self.product.x_costo_real)

    def test_draft_receipt_rejected_without_mutation(self):
        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.supplier.id, 'location_dest_id': self.warehouse.lot_stock_id.id,
            'company_id': self.company.id,
        })
        costing = self._import(receipt)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            costing.validar()
        self.assertFalse(costing.sequence_id)
        self.assertFalse(receipt.ponderacion)
        self.assertFalse(self.product.x_costo_real)

    def test_company_boundary_for_header_lines_and_cost_history(self):
        costing = self._import(self._receipt())
        costing.validar()
        foreign_company = self.env['res.company'].sudo().create({'name': 'Synthetic other import company'})
        foreign_user = new_test_user(self.env, login='synthetic_foreign_import_operator',
            groups='stock.group_stock_manager', company_id=foreign_company.id,
            company_ids=[Command.set(foreign_company.ids)])
        for record in (costing, costing.import_line_id, costing.import_gsto_id, costing.costo_id):
            foreign_model = self.env[record._name].with_user(foreign_user).with_context(
                allowed_company_ids=foreign_company.ids)
            self.assertFalse(foreign_model.search([('id', 'in', record.ids)]))
            with self.assertRaises(AccessError), self.cr.savepoint():
                foreign_model.browse(record.ids).read(['id'])

    def test_stock_manager_alone_cannot_change_product_cost(self):
        receipt = self._receipt()
        costing = self._import(receipt)
        stock_only = new_test_user(self.env, login='synthetic_stock_without_product_edit',
            groups='stock.group_stock_manager', company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)])
        self.assertFalse(stock_only.has_group('product.group_product_manager'))
        with self.assertRaises(AccessError), self.cr.savepoint():
            costing.with_user(stock_only).validar()
        self.assertFalse(costing.sequence_id)
        self.assertFalse(receipt.ponderacion)
        self.assertFalse(self.product.x_costo_real)

    def test_foreign_currency_expense_and_backdated_cost(self):
        receipt = self._receipt()
        currency = self.env['res.currency'].with_context(active_test=False).search([
            ('id', '!=', self.company.currency_id.id), ('name', 'in', ['USD', 'EUR'])], limit=1)
        self.assertTrue(currency)
        currency.active = True
        today = fields.Date.today()
        valuation_date = today - timedelta(days=1)
        self.env['res.currency.rate'].create([
            {'currency_id': currency.id, 'company_id': self.company.id,
             'name': valuation_date, 'rate': 0.5},
            {'currency_id': currency.id, 'company_id': self.company.id,
             'name': today, 'rate': 0.25},
        ])
        self.assertAlmostEqual(currency._convert(
            1, self.company.currency_id, self.company, valuation_date, round=False), 2)
        costing = self._import(receipt)
        costing.write({'date': valuation_date, 'currency_id': currency.id})
        costing.import_gsto_id.write({'amount': 40, 'currency_id': self.company.currency_id.id})
        costing.validar()
        self.assertEqual(costing.date, valuation_date)
        self.assertAlmostEqual(costing.amount_total_gasto, 20)
        self.assertAlmostEqual(costing.porcentaje, 10)
        self.assertAlmostEqual(costing.costo_id.costo_real, 220)
        self.assertAlmostEqual(self.product.x_costo_real, 220)

    def test_purchase_dozen_discount_normalized_to_units(self):
        unit = self.env.ref('uom.product_uom_unit')
        dozen = self.env.ref('uom.product_uom_dozen')
        self.product.uom_id = unit
        vendor = self.env['res.partner'].create({'name': 'Synthetic import supplier'})
        purchase = self.env['purchase.order'].create({
            'partner_id': vendor.id, 'company_id': self.company.id,
            'currency_id': self.company.currency_id.id,
            'picking_type_id': self.warehouse.in_type_id.id,
            'order_line': [Command.create({
                'product_id': self.product.id, 'name': 'Synthetic dozen',
                'product_qty': 2, 'uom_id': dozen.id, 'price_unit': 120,
                'discount': 10, 'tax_ids': [Command.clear()],
                'date_planned': fields.Datetime.now(),
            })],
        })
        self.assertAlmostEqual(purchase.order_line.price_unit_discounted, 108)
        purchase.button_confirm()
        receipt = purchase.picking_ids
        self.assertEqual(len(receipt), 1)
        move = receipt.move_ids
        self.assertEqual(len(move), 1)
        move.quantity = move.product_uom_qty
        move.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        costing = self.env['import.product.mega'].new({
            'date': fields.Date.today(), 'company_id': self.company.id,
            'currency_id': self.company.currency_id.id,
            'stock_pick_ids': [Command.set(receipt.ids)],
        })
        costing._onchange_stock_pick_ids()
        self.assertEqual(len(costing.import_line_id), 1)
        line = costing.import_line_id
        self.assertAlmostEqual(line.quantity, 24)
        self.assertAlmostEqual(line.price_unit, 9)
        self.assertAlmostEqual(line.price_subtotal, 216)
