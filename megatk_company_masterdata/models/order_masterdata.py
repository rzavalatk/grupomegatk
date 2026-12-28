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
        # An explicitly foreign business record cannot become a transaction
        # reference merely because it is linked to an internal user.
        if own.id in env.user.company_ids.sudo().partner_id.ids:
            return
        if not own.company_id and not own.partner_share:
            return
    raise AccessError(_('Select a customer, supplier or product belonging to the document company.'))


def _order_vals_check(model, vals, partner_fields, order=None):
    env = model.env
    company = env['res.company'].browse(vals['company_id']) if vals.get('company_id') else (order.company_id if order else env.company)
    for field in partner_fields:
        if field in vals:
            partner = env['res.partner'].browse(vals[field])
        elif order and 'company_id' in vals:
            partner = order[field]
        else:
            continue
        _validate_reference(env, company, partner)
    if order and 'company_id' in vals:
        for line in order.order_line:
            _validate_reference(env, company, line.product_id)


def _line_vals_check(model, vals, parent_model, line=None):
    if 'product_id' not in vals and 'order_id' not in vals:
        return
    env = model.env
    order = env[parent_model].browse(vals['order_id']) if vals.get('order_id') else (line.order_id if line else env[parent_model])
    if not order:
        return
    product = env['product.product'].browse(vals['product_id']) if 'product_id' in vals else (line.product_id if line else env['product.product'])
    _validate_reference(env, order.company_id, product)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            _order_vals_check(self, vals, ('partner_id', 'partner_invoice_id', 'partner_shipping_id'))
        return super().create(vals_list)

    def write(self, vals):
        for order in self:
            _order_vals_check(self, vals, ('partner_id', 'partner_invoice_id', 'partner_shipping_id'), order)
        return super().write(vals)

    @api.constrains('partner_id', 'partner_invoice_id', 'partner_shipping_id', 'company_id', 'order_line')
    def _megatk_check_masterdata_company(self):
        for order in self:
            for partner in (order.partner_id, order.partner_invoice_id, order.partner_shipping_id):
                _validate_reference(self.env, order.company_id, partner)
            for line in order.order_line:
                _validate_reference(self.env, order.company_id, line.product_id)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            _line_vals_check(self, vals, 'sale.order')
        return super().create(vals_list)

    def write(self, vals):
        for line in self:
            _line_vals_check(self, vals, 'sale.order', line)
        return super().write(vals)

    @api.constrains('product_id', 'order_id', 'company_id')
    def _megatk_check_masterdata_company(self):
        for line in self:
            _validate_reference(self.env, line.order_id.company_id, line.product_id)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            _order_vals_check(self, vals, ('partner_id',))
        return super().create(vals_list)

    def write(self, vals):
        for order in self:
            _order_vals_check(self, vals, ('partner_id',), order)
        return super().write(vals)

    @api.constrains('partner_id', 'company_id', 'order_line')
    def _megatk_check_masterdata_company(self):
        for order in self:
            _validate_reference(self.env, order.company_id, order.partner_id)
            for line in order.order_line:
                _validate_reference(self.env, order.company_id, line.product_id)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            _line_vals_check(self, vals, 'purchase.order')
        return super().create(vals_list)

    def write(self, vals):
        for line in self:
            _line_vals_check(self, vals, 'purchase.order', line)
        return super().write(vals)

    @api.constrains('product_id', 'order_id', 'company_id')
    def _megatk_check_masterdata_company(self):
        for line in self:
            _validate_reference(self.env, line.order_id.company_id, line.product_id)
