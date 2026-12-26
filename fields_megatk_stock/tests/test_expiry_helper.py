from datetime import timedelta

from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestExpiryHelper20(TransactionCase):
    def test_lot_reference_filters_stock_and_expired_lots(self):
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        product = self.env["product.product"].create({
            "name": "Synthetic lot item", "type": "consu", "is_storable": True,
            "tracking": "lot", "use_expiration_date": True,
            "expiration_time": 30, "use_time": 2, "removal_time": 3, "alert_time": 4,
        })
        today = fields.Datetime.now()
        lots = self.env["stock.lot"].create([
            {"name": "SYN-VALID", "product_id": product.id,
             "expiration_date": today + timedelta(days=30)},
            {"name": "SYN-EXPIRED", "product_id": product.id,
             "expiration_date": today - timedelta(days=2)},
            {"name": "SYN-NO-STOCK", "product_id": product.id,
             "expiration_date": today + timedelta(days=15)},
        ])
        for lot in lots[:2]:
            self.env["stock.quant"]._update_available_quantity(product, warehouse.lot_stock_id, 1, lot_id=lot)
        lots.invalidate_recordset(["product_qty"])
        template = product.product_tmpl_id
        template.invalidate_recordset(["valid_lot_ids"])
        self.assertIn(lots[0], template.valid_lot_ids)
        self.assertNotIn(lots[1], template.valid_lot_ids)
        self.assertNotIn(lots[2], template.valid_lot_ids)
        template.lot_reference_id = lots[0]
        self.assertEqual(template.expiration_date_helper, lots[0].expiration_date.date())

        provisional = self.env["stock.lot"].new({
            "name": "SYN-HELPER", "product_id": product.id,
            "expiration_date_helper": (today + timedelta(days=20)).date(),
        })
        provisional._onchange_expiration_date_helper()
        self.assertEqual(provisional.expiration_date.date(), provisional.expiration_date_helper)
        self.assertEqual(provisional.alert_date, provisional.expiration_date - timedelta(days=4))
