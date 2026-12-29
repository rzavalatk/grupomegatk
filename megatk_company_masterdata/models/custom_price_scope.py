from odoo import _, api, models
from odoo.exceptions import AccessError


def _strict(record):
    return (not record.env.su and record.env.user._is_internal()
            and record.env.company.megatk_strict_masterdata)


class CustomPriceList(models.Model):
    _inherit = 'lista.precios.megatk'

    @api.model_create_multi
    def create(self, vals_list):
        if _strict(self):
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                vals.setdefault('company_id', self.env.context.get('default_company_id', self.env.company.id))
                if vals['company_id'] != self.env.company.id:
                    raise AccessError(_('The sales price list must belong to the active company.'))
        return super().create(vals_list)

    def write(self, vals):
        if _strict(self) and 'company_id' in vals and vals['company_id'] != self.env.company.id:
            raise AccessError(_('The sales price list must belong to the active company.'))
        return super().write(vals)


class CustomPriceLine(models.Model):
    _inherit = 'lista.precios.megatk.line'

    @api.model_create_multi
    def create(self, vals_list):
        if not _strict(self):
            return super().create(vals_list)
        with self.env.cr.savepoint():
            records = super().create(vals_list)
            records.check_access('read')
        return records

    def write(self, vals):
        if not _strict(self):
            return super().write(vals)
        self.check_access('write')
        with self.env.cr.savepoint():
            result = super().write(vals)
            # Reject a new parent or product that crosses company scope.
            self.check_access('write')
        return result


class CustomProductPrice(models.Model):
    _inherit = 'lista.precios.producto'

    @api.model_create_multi
    def create(self, vals_list):
        if not _strict(self):
            return super().create(vals_list)
        with self.env.cr.savepoint():
            records = super().create(vals_list)
            records.check_access('read')
        return records

    def write(self, vals):
        if not _strict(self):
            return super().write(vals)
        self.check_access('write')
        with self.env.cr.savepoint():
            result = super().write(vals)
            self.check_access('write')
        return result


_PRICE_FIELDS = ('precio_id', 'precio_ids')


def _validate_document_price(env, company, product, price, effective=False):
    if not price or env.su or not env.user._is_internal() or not company.sudo().megatk_strict_masterdata:
        return
    # Do not grant access merely because a document accepts a direct ID.
    price.check_access('read')
    owned = price.sudo()
    if not owned.exists():
        raise AccessError(_('Select a valid sales price for the document company.'))
    template = owned.product_id
    if (not template or (template.company_id != company
            and not (owned.lista_id and not template.company_id and template.megatk_shared_technical))
            or (owned.lista_id and owned.lista_id.company_id != company)):
        raise AccessError(_('The sales price must belong to the document company.'))
    if (product and product.sudo().product_tmpl_id != template) or (effective and not product):
        raise AccessError(_('The sales price must belong to the selected product.'))


def _check_line_values(model, vals, parent_field, parent_model, line=None):
    env = model.env
    if env.su or not env.user._is_internal():
        return
    if not any(field in vals for field in _PRICE_FIELDS + ('product_id', parent_field)):
        return
    parent_id = vals.get(parent_field, env.context.get('default_' + parent_field))
    if parent_field in vals or not line:
        parent = env[parent_model].browse(parent_id) if parent_id else env[parent_model]
    else:
        parent = line[parent_field]
    company = parent.company_id if parent else env.company
    if not company.sudo().megatk_strict_masterdata:
        return
    product = (env['product.product'].browse(vals['product_id']) if 'product_id' in vals
        else (line.product_id if line else env['product.product']))
    for field in _PRICE_FIELDS:
        price = (env['lista.precios.producto'].browse(vals[field]) if field in vals
            else (line[field] if line else env['lista.precios.producto']))
        _validate_document_price(env, company, product, price)


def _check_effective_prices(lines):
    if lines.env.su or not lines.env.user._is_internal():
        return
    for line in lines:
        if not line.company_id.sudo().megatk_strict_masterdata:
            continue
        for field in _PRICE_FIELDS:
            _validate_document_price(lines.env, line.company_id, line.product_id, line[field], effective=True)


class SaleOrderLinePriceScope(models.Model):
    _inherit = 'sale.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            _check_line_values(self, vals, 'order_id', 'sale.order')
        records = super().create(vals_list)
        _check_effective_prices(records)
        return records

    def write(self, vals):
        if not any(field in vals for field in _PRICE_FIELDS + ('product_id', 'order_id')):
            return super().write(vals)
        if self.env.su or not self.env.user._is_internal():
            return super().write(vals)
        if not _strict(self) and not self.sudo().mapped('company_id').filtered('megatk_strict_masterdata'):
            return super().write(vals)
        self.check_access('write')
        for line in self:
            _check_line_values(self, vals, 'order_id', 'sale.order', line)
        result = super().write(vals)
        _check_effective_prices(self)
        return result


class AccountMoveLinePriceScope(models.Model):
    _inherit = 'account.move.line'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            _check_line_values(self, vals, 'move_id', 'account.move')
        records = super().create(vals_list)
        _check_effective_prices(records)
        return records

    def write(self, vals):
        if not any(field in vals for field in _PRICE_FIELDS + ('product_id', 'move_id')):
            return super().write(vals)
        if self.env.su or not self.env.user._is_internal():
            return super().write(vals)
        if not _strict(self) and not self.sudo().mapped('company_id').filtered('megatk_strict_masterdata'):
            return super().write(vals)
        self.check_access('write')
        for line in self:
            _check_line_values(self, vals, 'move_id', 'account.move', line)
        result = super().write(vals)
        _check_effective_prices(self)
        return result
