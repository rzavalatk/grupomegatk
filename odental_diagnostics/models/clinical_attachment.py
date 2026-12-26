from odoo import api, models
from odoo.exceptions import UserError


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @api.model
    def _odental_check_clinical_file_mutable(self, res_model, res_field, res_id):
        if res_model != "odental.clinical.image" or res_field != "file_data" or not res_id:
            return
        # Read only the lifecycle state; do not grant attachment or patient access.
        image = self.env["odental.clinical.image"].sudo().browse(res_id).exists()
        if image and image.state in ("final", "archived"):
            raise UserError("No se puede alterar el archivo de una imagen clínica finalizada.")

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(["res_model", "res_field", "res_id"])
        for vals in vals_list:
            linked = dict(defaults, **vals)
            self._odental_check_clinical_file_mutable(
                linked.get("res_model"), linked.get("res_field"), linked.get("res_id"),
            )
        return super().create(vals_list)

    def write(self, vals):
        for attachment in self.sudo():
            self._odental_check_clinical_file_mutable(
                attachment.res_model, attachment.res_field, attachment.res_id,
            )
            # Also prevent moving a different attachment onto a finalized file field.
            self._odental_check_clinical_file_mutable(
                vals.get("res_model", attachment.res_model),
                vals.get("res_field", attachment.res_field),
                vals.get("res_id", attachment.res_id),
            )
        return super().write(vals)

    def unlink(self):
        for attachment in self.sudo():
            self._odental_check_clinical_file_mutable(
                attachment.res_model, attachment.res_field, attachment.res_id,
            )
        return super().unlink()
