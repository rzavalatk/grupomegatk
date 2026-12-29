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
