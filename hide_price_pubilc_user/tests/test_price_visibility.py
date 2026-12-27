"""Synthetic UI and response confidentiality checks; no production website or external calls."""
from lxml import html

from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestRegisteredPriceVisibility(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith("grupomegatk-codex-odoo20-parallel-20261224-"):
            raise AssertionError("Website checks require isolated synthetic lab")
        cls.website = cls.env.company.website_id or cls.env["website"].search([], limit=1)
        if not cls.website:
            cls.website = cls.env["website"].create({
                "name": "QA Catalog Website",
                "company_id": cls.env.company.id,
            })
        cls.website.ecommerce_access = "everyone"
        cls.product = cls.env["product.template"].create({
            "name": "QA Visible Catalog Widget",
            "sale_ok": True,
            "website_published": True,
            "list_price": 12789.43,
        })
        env = cls.env(context=dict(cls.env.context, no_reset_password=True))
        cls.portal = new_test_user(env, login="qa_price_portal",
                                   groups="base.group_portal", password="qa_price_portal")
        cls.internal = new_test_user(env, login="qa_price_internal",
                                     groups="base.group_user", password="qa_price_internal")

    def _pages(self):
        shop = self.url_open("/shop?search=QA+Visible+Catalog+Widget")
        product = self.url_open(self.product.website_url)
        self.assertEqual(shop.status_code, 200)
        self.assertEqual(product.status_code, 200)
        for response in (shop, product):
            self.assertIn(self.product.name, response.text)
        return html.fromstring(shop.content), html.fromstring(product.content)

    def _assert_prices_and_buttons(self, prices, buttons):
        shop, product = self._pages()
        self.assertEqual(bool(shop.xpath("//div[@class='product_price']")), prices)
        self.assertEqual(bool(product.xpath("//div[@name='product_price']")), prices)
        self.assertEqual(bool(shop.xpath("//div[@class='o_wsale_product_btn']")), buttons)
        self.assertEqual(bool(product.xpath("//div[@id='add_to_cart_wrap']")), buttons)

    def test_public_catalog_without_price_or_purchase_buttons(self):
        self._assert_prices_and_buttons(False, False)

    def test_registered_customer_price_visible_preserve_button_policy(self):
        self.authenticate(self.portal.login, self.portal.login)
        self._assert_prices_and_buttons(True, False)

    def test_internal_price_and_purchase_button_visible(self):
        self.authenticate(self.internal.login, self.internal.login)
        self._assert_prices_and_buttons(True, True)


    def _variant_info(self):
        result = self.url_open("/website_sale/get_combination_info", json={
            "jsonrpc": "2.0", "method": "call", "id": 1, "params": {
                "product_template_id": self.product.id,
                "product_id": self.product.product_variant_id.id,
                "combination": [], "add_qty": 1,
            },
        })
        self.assertEqual(result.status_code, 200)
        payload = result.json()
        self.assertNotIn("error", payload)
        return payload["result"]

    def test_public_variant_response_does_not_expose_price(self):
        info = self._variant_info()
        self.assertEqual(info["product_id"], self.product.product_variant_id.id)
        for key in ("price", "list_price", "raw_pricelist_price", "price_extra", "base_unit_price", "compare_list_price"):
            self.assertFalse(info.get(key), "Public response must not expose " + key)

    def test_registered_variant_response_keeps_price(self):
        self.authenticate(self.portal.login, self.portal.login)
        info = self._variant_info()
        self.assertGreater(info["price"], 0)

    def test_public_catalog_html_does_not_embed_synthetic_price(self):
        # Even if the visible price block is hidden, metadata and JSON
        # embedded in the page must not disclose the protected price.
        for route in ("/shop?search=QA+Visible+Catalog+Widget", self.product.website_url):
            response = self.url_open(route)
            self.assertEqual(response.status_code, 200)
            self.assertIn(self.product.name, response.text)
            for value in ("12789.43", "12,789.43", "12789,43", "12.789,43"):
                if value in response.text:
                    index = response.text.index(value)
                    self.fail("PRICE " + route + " " + response.text[max(0, index-48):index+35])
