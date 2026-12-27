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

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and self.env.user._is_internal() and self.env.company.megatk_strict_masterdata:
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                if vals.get('company_id') and vals['company_id'] != self.env.company.id:
                    raise AccessError(_('Select the owning company before creating a business master record.'))
                if not vals.get('company_id') and not vals.get('megatk_shared_technical'):
                    parent = self.browse(vals.get('parent_id'))
                    vals['company_id'] = (parent.company_id or self.env.company).id
        return super().create(vals_list)

    def write(self, vals):
        if (not self.env.su and self.env.user._is_internal()
                and self.env.company.megatk_strict_masterdata
                and 'company_id' in vals and vals['company_id'] != self.env.company.id):
            raise AccessError(_('Changing the ownership of a business master record requires a deliberate administrator migration.'))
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
