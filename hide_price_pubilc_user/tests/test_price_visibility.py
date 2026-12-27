"""Synthetic UI parity checks only; no production website or external calls."""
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
