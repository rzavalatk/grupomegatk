from odoo import _, api, models
from odoo.exceptions import AccessError


def _validate_reference(env, company, reference):
    # The existing strict switch is opt-in, and system / portal operations keep
    # their native access policy. Only inspect ownership metadata with sudo;
    # never return a foreign record or elevate the transaction itself.
    if not reference or env.su or not env.user._is_internal() or not company.sudo().megatk_strict_masterdata:
        return
    own = reference.sudo()
    if own._name == 'product.product':
        own = own.product_tmpl_id
    if own.company_id == company or (not own.company_id and own.megatk_shared_technical):
        return
    # Preserve the explicit system/contact exceptions from the master data
    # record rules, including legitimate internal company partners.
    if own._name == 'res.partner':
        if not own.partner_share or own.id in env.user.company_ids.sudo().partner_id.ids:
            return
    raise AccessError(_('Select a customer, supplier or product belonging to the document company.'))


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.constrains('partner_id', 'partner_invoice_id', 'partner_shipping_id', 'company_id', 'order_line')
    def _megatk_check_masterdata_company(self):
        for order in self:
            for partner in (order.partner_id, order.partner_invoice_id, order.partner_shipping_id):
                _validate_reference(self.env, order.company_id, partner)
            for line in order.order_line:
                _validate_reference(self.env, order.company_id, line.product_id)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.constrains('product_id', 'order_id', 'company_id')
    def _megatk_check_masterdata_company(self):
        for line in self:
            _validate_reference(self.env, line.order_id.company_id, line.product_id)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    @api.constrains('partner_id', 'company_id', 'order_line')
    def _megatk_check_masterdata_company(self):
        for order in self:
            _validate_reference(self.env, order.company_id, order.partner_id)
            for line in order.order_line:
                _validate_reference(self.env, order.company_id, line.product_id)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    @api.constrains('product_id', 'order_id', 'company_id')
    def _megatk_check_masterdata_company(self):
        for line in self:
            _validate_reference(self.env, line.order_id.company_id, line.product_id)
