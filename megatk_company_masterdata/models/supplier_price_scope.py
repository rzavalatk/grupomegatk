from odoo import _, api, models
from odoo.exceptions import AccessError


class ProductSupplierinfo(models.Model):
    _inherit = 'product.supplierinfo'

    def _megatk_supplier_strict(self):
        return (not self.env.su and self.env.user._is_internal()
                and self.env.company.megatk_strict_masterdata)

    def _megatk_check_supplier_reference(self, record):
        if not record:
            return
        # Inspect ownership only; never elevate the create, read or update.
        owned = record.sudo()
        if owned._name == 'product.product':
            owned = owned.product_tmpl_id
        if owned.company_id == self.env.company:
            return
        if not owned.company_id and owned.megatk_shared_technical:
            return
        raise AccessError(_('The vendor and product must belong to the active company.'))

    def _megatk_check_supplier_vals(self, vals):
        if 'company_id' in vals and vals['company_id'] != self.env.company.id:
            raise AccessError(_('Vendor prices must belong to the active company.'))
        for field, model in (('partner_id', 'res.partner'),
                ('product_tmpl_id', 'product.template'), ('product_id', 'product.product')):
            if vals.get(field):
                self._megatk_check_supplier_reference(self.env[model].browse(vals[field]))

    @api.model_create_multi
    def create(self, vals_list):
        if self._megatk_supplier_strict():
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                vals.setdefault('company_id', self.env.company.id)
                self._megatk_check_supplier_vals(vals)
        records = super().create(vals_list)
        if self._megatk_supplier_strict():
            records._megatk_check_supplier_scope()
        return records

    def write(self, vals):
        if self._megatk_supplier_strict():
            self._megatk_check_supplier_vals(vals)
            self.check_access('write')
        result = super().write(vals)
        if self._megatk_supplier_strict():
            self._megatk_check_supplier_scope()
        return result

    def _megatk_check_supplier_scope(self):
        # This also covers values defaulted or synchronized from product_id.
        for rec in self:
            owned = rec.sudo()
            if owned.company_id != self.env.company:
                raise AccessError(_('Vendor prices must belong to the active company.'))
            for field in ('partner_id', 'product_tmpl_id', 'product_id'):
                self._megatk_check_supplier_reference(owned[field])
            if owned.product_id and owned.product_id.product_tmpl_id != owned.product_tmpl_id:
                raise AccessError(_('The selected variant must belong to the vendor price product.'))
