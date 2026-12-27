from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ResGroups(models.Model):
    _inherit = "res.groups"

    restriction_company_ids = fields.Many2many(
        "res.company",
        "res_groups_restriction_company_rel",
        "group_id",
        "company_id",
        string="Empresa",
        help="Empresas donde este grupo aplica su restriccion.",
    )


class ResUsers(models.Model):
    _inherit = "res.users"

    def _company_restriction_active_for_group(self, group_xmlid, company=None):
        self.ensure_one()
        group = self.env.ref(group_xmlid, raise_if_not_found=False)
        if not group:
            return False

        company = company or self.env.company
        return bool(group.restriction_company_ids and company in group.restriction_company_ids)

    def _has_group_for_company_restriction(self, group_xmlid, company=None):
        self.ensure_one()
        if not self.has_group(group_xmlid):
            return False
        return self._company_restriction_active_for_group(group_xmlid, company=company)


class StockQuant(models.Model):
    _inherit = "stock.quant"

    def action_apply_inventory(self, date=None):
        user = self.env.user
        for quant in self:
            company = quant.company_id or self.env.company
            if (user._company_restriction_active_for_group(
                    "grupos_accesos.group_inventory_adjustments_access", company=company)
                    and not user.has_group("grupos_accesos.group_inventory_adjustments_access")):
                raise AccessError(_("No tiene permisos para aplicar ajustes de inventario en esta empresa."))
        return super().action_apply_inventory(date=date)


class StockMoveScrapAccess(models.Model):
    # Odoo 20 represents scrap as stock.move, rather than stock.scrap.
    _inherit = "stock.move"

    def _check_scrap_access_by_company(self):
        user = self.env.user
        for move in self:
            if (user._company_restriction_active_for_group(
                    "grupos_accesos.group_inventory_scrap_access",
                    company=move.company_id or self.env.company)
                    and not user.has_group("grupos_accesos.group_inventory_scrap_access")):
                raise AccessError(_("No tiene permisos para operar desechos de inventario en esta empresa."))

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        moves.filtered("is_scrap")._check_scrap_access_by_company()
        return moves

    def write(self, vals):
        self.filtered(lambda move: move.is_scrap or vals.get("is_scrap"))._check_scrap_access_by_company()
        result = super().write(vals)
        self.filtered("is_scrap")._check_scrap_access_by_company()
        return result

    def action_scrap(self):
        self._check_scrap_access_by_company()
        return super().action_scrap()

    def _action_scrap(self):
        self._check_scrap_access_by_company()
        return super()._action_scrap()

    def _action_done(self, *args, **kwargs):
        self.filtered("is_scrap")._check_scrap_access_by_company()
        return super()._action_done(*args, **kwargs)
