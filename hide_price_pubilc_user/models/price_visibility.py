from odoo import models
from odoo.http import request


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @staticmethod
    def _hide_public_website_prices():
        # Use the actual website request identity, not an elevated recordset
        # or a client-controlled context flag. Backend pricing is untouched.
        return bool(request and request.is_frontend and request.env.user._is_public())

    def _get_additional_combination_info(self, *args, **kwargs):
        info = super()._get_additional_combination_info(*args, **kwargs)
        if self._hide_public_website_prices():
            for key in ('price', 'list_price', 'raw_pricelist_price', 'price_extra',
                        'base_unit_price', 'compare_list_price'):
                if key in info:
                    info[key] = 0.0
            if 'packaging_prices' in info:
                info['packaging_prices'] = {key: 0.0 for key in info['packaging_prices']}
            info.update(hide_price=True, prevent_sale=True, has_discounted_price=False,
                        show_extra_price=False)
        return info

    def _get_sales_prices(self, pricelist_sudo, fiscal_position_sudo, website):
        prices = super()._get_sales_prices(pricelist_sudo, fiscal_position_sudo, website)
        if self._hide_public_website_prices():
            for info in prices.values():
                for key in ('price_reduce', 'raw_pricelist_price', 'base_price', 'base_unit_price'):
                    if key in info:
                        info[key] = 0.0
        return prices

    def _get_google_analytics_list_data_batch(self, products_prices, website, item_list_name):
        data = super()._get_google_analytics_list_data_batch(products_prices, website, item_list_name)
        if self._hide_public_website_prices():
            for info in data.values():
                info.pop('price', None)
                info.pop('discount', None)
        return data

    def _get_google_analytics_data(self, product, combination_info):
        data = super()._get_google_analytics_data(product, combination_info)
        if self._hide_public_website_prices():
            data.pop('price', None)
            data.pop('discount', None)
        return data


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _prepare_jsonld_vals(self, **kwargs):
        values = super()._prepare_jsonld_vals(**kwargs)
        if self.env['product.template']._hide_public_website_prices():
            # Product SEO structured data is public even when the price div
            # is not rendered. Keep product identity, omit the priced offer.
            values.pop('offers', None)
        return values
