from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestStockAvailability20(TransactionCase):
    def test_goods_stock_guard_respects_source_location(self):
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        self.assertTrue(warehouse)
        source = warehouse.lot_stock_id
        other = self.env["stock.location"].create({
            "name": "Synthetic alternate stock", "usage": "internal",
            "location_id": warehouse.view_location_id.id,
        })
        customer = self.env.ref("stock.stock_location_customers")
        product = self.env["product.product"].create({
            "name": "Synthetic tracked goods", "type": "consu", "is_storable": True,
        })
        self.assertTrue(product.is_storable)
        self.env["stock.quant"]._update_available_quantity(product, source, 2)
        self.env["stock.quant"]._update_available_quantity(product, other, 10)
        picking = self.env["stock.picking"].create({
            "picking_type_id": warehouse.out_type_id.id,
            "location_id": source.id, "location_dest_id": customer.id,
        })
        move = self.env["stock.move"].create({
            "product_id": product.id, "product_uom_qty": 3,
            "uom_id": product.uom_id.id, "picking_id": picking.id,
            "location_id": source.id, "location_dest_id": customer.id,
        })
        self.assertTrue(picking._get_availability_error_messages())
        with self.assertRaises(UserError), self.cr.savepoint():
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        self.env["stock.quant"]._update_available_quantity(product, source, 1)
        self.assertFalse(picking._get_availability_error_messages())
        self.assertEqual(move.product_uom_qty, 3)
