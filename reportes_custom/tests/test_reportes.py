from lxml import html as lxml_html

from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSyntheticReports(TransactionCase):
    def test_quote_variants_render_without_confirmation(self):
        partner = self.env["res.partner"].create({"name": "Synthetic report customer"})
        product = self.env["product.product"].create({
            "name": "Synthetic report product", "list_price": 120.0,
        })
        tax_group = self.env["account.tax.group"].create({
            "name": "Synthetic tax group", "company_id": self.env.company.id,
        })
        tax = self.env["account.tax"].create({
            "name": "Synthetic 15 percent tax", "amount": 15.0, "amount_type": "percent",
            "type_tax_use": "sale", "tax_group_id": tax_group.id, "company_id": self.env.company.id,
        })
        order = self.env["sale.order"].create({
            "partner_id": partner.id,
            "order_line": [Command.create({
                "product_id": product.id, "product_uom_qty": 2,
                "price_unit": 120.0, "tax_ids": [Command.set(tax.ids)],
            })],
        })
        self.assertAlmostEqual(order.amount_untaxed, 240.0, places=2)
        self.assertAlmostEqual(order.amount_total, 276.0, places=2)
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
                html, _type = self.env["ir.actions.report"]._render_qweb_html(xmlid, docids=order.ids)
                text = html.decode() if isinstance(html, bytes) else str(html)
                visible = lxml_html.fromstring(text).text_content()
                self.assertIn("Synthetic report customer", visible)
                self.assertIn("Synthetic report product", visible)
                self.assertIn("240", visible)
                self.assertIn("276", visible)
                if xmlid.endswith("printex"):
                    self.assertIn(tax_group.name, visible)
        self.assertEqual(order.state, "draft")


    def test_purchase_and_dispatch_render_without_confirming(self):
        partner = self.env["res.partner"].create({"name": "Synthetic purchasing customer"})
        product = self.env["product.product"].create({
            "name": "Synthetic dispatch product", "type": "consu", "is_storable": True,
        })
        purchase = self.env["purchase.order"].create({
            "partner_id": partner.id, "note": "Synthetic purchasing terms",
            "order_line": [Command.create({
                "product_id": product.id, "name": product.name, "product_qty": 2,
                "uom_id": product.uom_id.id, "price_unit": 100,
                "date_planned": fields.Datetime.now(),
            })],
        })
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "reportes_custom.purchase_order_custom", docids=purchase.ids,
        )
        text = html.decode() if isinstance(html, bytes) else str(html)
        self.assertIn(product.name, text)
        self.assertIn("Synthetic purchasing terms", text)
        self.assertEqual(purchase.state, "draft")
        self.assertEqual(purchase.etapa_orden, "orden_p_s")
        self.assertEqual([key for key, _label in purchase._fields["etapa_orden"].selection],
                         ["orden_p_s", "orden_p_t", "orden_p_d", "orden_t", "orden_a", "orden_i", "orden_l"])
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", self.env.company.id)], limit=1)
        customer = self.env.ref("stock.stock_location_customers")
        picking = self.env["stock.picking"].create({
            "partner_id": partner.id, "picking_type_id": warehouse.out_type_id.id,
            "location_id": warehouse.lot_stock_id.id, "location_dest_id": customer.id,
            "move_ids": [Command.create({
                "product_id": product.id, "product_uom_qty": 2, "uom_id": product.uom_id.id,
                "location_id": warehouse.lot_stock_id.id, "location_dest_id": customer.id,
            })],
        })
        for xmlid in ("reportes_custom.stock_picking_custom", "reportes_custom.stock_picking_custom_pos"):
            with self.subTest(xmlid=xmlid):
                html, _type = self.env["ir.actions.report"]._render_qweb_html(xmlid, docids=picking.ids)
                text = html.decode() if isinstance(html, bytes) else str(html)
                self.assertIn(product.name, text)
        self.assertEqual(picking.state, "draft")


    def test_task_report_fallback_without_studio_model(self):
        partner = self.env["res.partner"].create({"name": "Synthetic service customer"})
        project = self.env["project.project"].create({"name": "Synthetic service project"})
        task = self.env["project.task"].create({
            "name": "Synthetic service task", "project_id": project.id, "partner_id": partner.id,
        })
        self.assertFalse(task._get_task_worksheet_record())
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "reportes_custom.action_report_hoja_trabajo_task", docids=task.ids,
        )
        text = html.decode() if isinstance(html, bytes) else str(html)
        self.assertIn(partner.name, text)
        self.assertIn(task.name.upper(), text)  # Existing worksheet title is uppercase.


@tagged("post_install", "-at_install")
class TestSyntheticInvoiceReports(AccountTestInvoicingCommon):
    def test_invoice_variants_render_without_posting(self):
        # Exercise the existing authorized fiscal/price roles, not a superuser or expanded ACL.
        groups = [self.env.ref("sar.sar_fiscal_seq_user")]
        price_role = self.env.ref("precios_megatk.usuario_lista_precio_megatk", raise_if_not_found=False)
        if price_role:
            groups.append(price_role)
        self.env.user.write({"group_ids": [Command.link(g.id) for g in groups]})
        self.env.company.company_registry = "SYNTHETIC-REGISTRY-ONLY"
        self.partner_a.name = "Synthetic invoice customer"
        self.product_a.name = "Synthetic invoice product"
        invoice = self.env["account.move"].create({
            "move_type": "out_invoice", "partner_id": self.partner_a.id,
            "company_id": self.env.company.id,
            "journal_id": self.company_data["default_journal_sale"].id,
            "invoice_date": fields.Date.today(),
            "invoice_line_ids": [Command.create({
                "product_id": self.product_a.id, "name": self.product_a.name,
                "quantity": 2, "price_unit": 100,
            })],
        })
        self.assertEqual(invoice.state, "draft")
        for xmlid in (
            "reportes_custom.account_factura_custom",
            "reportes_custom.account_factura_custom_klam",
            "reportes_custom.account_factura_custom_printex",
            "reportes_custom.account_factura_pos_custom",
        ):
            with self.subTest(xmlid=xmlid):
                report = self.env.ref(xmlid, raise_if_not_found=False)
                self.assertTrue(report, f"Missing invoice report {xmlid}")
                html, _type = self.env["ir.actions.report"]._render_qweb_html(xmlid, docids=invoice.ids)
                text = html.decode() if isinstance(html, bytes) else str(html)
                self.assertIn(self.product_a.name, text)
                if xmlid == "reportes_custom.account_factura_custom":
                    self.assertIn("SYNTHETIC-REGISTRY-ONLY", text)
                if xmlid.endswith("printex"):
                    self.assertTrue(invoice.currency_id.amount_to_text(invoice.amount_total).strip())
        self.assertEqual(invoice.state, "draft")
        self.assertFalse(invoice.internal_number)
