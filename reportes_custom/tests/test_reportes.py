from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSyntheticReports(TransactionCase):
    def test_quote_variants_render_without_confirmation(self):
        partner = self.env["res.partner"].create({"name": "Synthetic report customer"})
        product = self.env["product.product"].create({
            "name": "Synthetic report product", "list_price": 120.0,
        })
        order = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": product.id, "product_uom_qty": 2,
                "price_unit": 120.0,
            })],
        })
        self.assertEqual(order.state, "draft")
        for xmlid in (
            "reportes_custom.sale_order_cotizacion_custom",
            "reportes_custom.sale_order_cotizacion_KLAM",
            "reportes_custom.sale_order_cotizacion_custom_proforma",
            "reportes_custom.sale_order_cotizacion_custom_printex",
        ):
            with self.subTest(xmlid=xmlid):
                report = self.env.ref(xmlid, raise_if_not_found=False)
                self.assertTrue(report, f"Missing report action {xmlid}")
                html, _type = self.env["ir.actions.report"]._render_qweb_html(xmlid, res_ids=order.ids)
                text = html.decode() if isinstance(html, bytes) else str(html)
                self.assertIn("Synthetic report customer", text)
                self.assertIn("Synthetic report product", text)
        self.assertEqual(order.state, "draft")
