from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ResCompany(models.Model):
    _inherit = 'res.company'

    megatk_strict_masterdata = fields.Boolean(
        string='Strict company master data', default=False,
        help='Enable only after classifying existing shared contacts and catalog records.'
    )

    def write(self, vals):
        res = super().write(vals)
        if 'megatk_strict_masterdata' in vals:
            self.env['ir.access']._clear_caches()
        return res


class ResPartner(models.Model):
    _inherit = 'res.partner'

    megatk_shared_technical = fields.Boolean(
        string='Approved shared technical record', default=False, groups='base.group_system'
    )

    def _megatk_strict_partner_scope(self):
        return (not self.env.su and self.env.user._is_internal()
                and self.env.company.megatk_strict_masterdata)

    def _megatk_check_parent_company_scope(self, parent_id):
        if not parent_id:
            return
        parent = self.browse(parent_id)
        parent.check_access('read')
        # Only inspect ownership metadata. Do not elevate the caller's
        # operation, or use sudo to fetch an inaccessible contact's data.
        owner = parent.sudo().company_id
        if owner != self.env.company and not (not owner and parent.sudo().megatk_shared_technical):
            raise AccessError(_('The parent contact must belong to the selected company.'))

    @api.model_create_multi
    def create(self, vals_list):
        strict = self._megatk_strict_partner_scope()
        if strict:
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                self._megatk_check_parent_company_scope(vals.get('parent_id', self.env.context.get('default_parent_id')))
                if vals.get('company_id') and vals['company_id'] != self.env.company.id:
                    raise AccessError(_('Select the owning company before creating a business master record.'))
                if not vals.get('company_id') and not vals.get('megatk_shared_technical'):
                    vals['company_id'] = self.env.company.id
        records = super().create(vals_list)
        if strict:
            for record in records:
                # Validate effective defaults and any parent assigned by
                # inherited create logic, not only explicit payloads.
                record._megatk_check_parent_company_scope(record.sudo().parent_id.id)
        return records

    def write(self, vals):
        if self._megatk_strict_partner_scope():
            if 'company_id' in vals and vals['company_id'] != self.env.company.id:
                raise AccessError(_('Changing the ownership of a business master record requires a deliberate administrator migration.'))
            if 'parent_id' in vals:
                self.check_access('write')
                self._megatk_check_parent_company_scope(vals['parent_id'])
        return super().write(vals)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    megatk_shared_technical = fields.Boolean(
        string='Approved shared technical product', default=False, groups='base.group_system'
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and self.env.user._is_internal() and self.env.company.megatk_strict_masterdata:
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                if vals.get('company_id') and vals['company_id'] != self.env.company.id:
                    raise AccessError(_('Select the owning company before creating a business master record.'))
                if not vals.get('company_id') and not vals.get('megatk_shared_technical'):
                    vals['company_id'] = self.env.company.id
        return super().create(vals_list)

    def write(self, vals):
        if (not self.env.su and self.env.user._is_internal()
                and self.env.company.megatk_strict_masterdata
                and 'company_id' in vals and vals['company_id'] != self.env.company.id):
            raise AccessError(_('Changing the ownership of a business master record requires a deliberate administrator migration.'))
        return super().write(vals)
