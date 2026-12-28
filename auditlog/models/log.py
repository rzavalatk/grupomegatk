# Copyright 2015 ABF OSIELL <https://osiell.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import _, api, fields, models
from odoo.exceptions import UserError, AccessError
from odoo.tools.safe_eval import safe_eval


class AuditlogLog(models.Model):
    _name = "auditlog.log"
    _description = "Auditlog - Log"
    _order = "create_date desc"

    name = fields.Char("Resource Name", size=64)
    company_id = fields.Many2one("res.company", index=True, readonly=True)
    elevated_execution = fields.Boolean(readonly=True)
    model_id = fields.Many2one(
        "ir.model", string="Model", index=True, ondelete="set null"
    )
    model_name = fields.Char(readonly=True)
    model_model = fields.Char(string="Technical Model Name", readonly=True)
    res_id = fields.Integer("Resource ID")
    res_ids = fields.Char("Resource IDs")
    user_id = fields.Many2one("res.users", string="User")
    method = fields.Char(size=64)
    line_ids = fields.One2many("auditlog.log.line", "log_id", string="Fields updated")
    http_session_id = fields.Many2one(
        "auditlog.http.session", string="Session", index=True
    )
    http_request_id = fields.Many2one(
        "auditlog.http.request", string="HTTP Request", index=True
    )
    log_type = fields.Selection(
        [("full", "Full log"), ("fast", "Fast log")], string="Type"
    )

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def write(self, vals):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def show_res_ids(self):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")


    def unlink(self):
        raise AccessError("Audit history cannot be deleted.")

    @api.model
    def _record_partner_metadata(self, records, operation, company_by_id=None):
        # Only the explicit partner hook calls this private entry point.
        if operation not in ('create','write','read','export_data','unlink'):
            raise AccessError("Unrecognized audit operation.")
        if not self.env.registry.ready:
            return
        company_by_id = company_by_id or {}
        values=[]
        model=self.env.ref('base.model_res_partner')
        for rid,cid in company_by_id.items():
            if not cid or not self.env['res.company'].sudo().browse(cid).audit_partner_metadata_enabled:
                continue
            values.append({'name':'res.partner','model_id':model.id,'model_name':model.name,
                           'model_model':'res.partner','res_id':rid,'company_id':cid,
                           'user_id':records.env.uid,'elevated_execution':records.env.su,
                           'method':operation,'log_type':'fast'})
        if values:
            super(AuditlogLog,self.sudo()).create(values)


class AuditlogLogLine(models.Model):
    _name = "auditlog.log.line"
    _description = "Auditlog - Log details (fields updated)"

    field_id = fields.Many2one(
        "ir.model.fields", ondelete="set null", string="Field", index=True
    )
    log_id = fields.Many2one(
        "auditlog.log", string="Log", ondelete="cascade", index=True
    )
    old_value = fields.Text(groups="base.group_no_one")
    new_value = fields.Text(groups="base.group_no_one")
    old_value_text = fields.Text("Old value Text", groups="base.group_no_one")
    new_value_text = fields.Text("New value Text", groups="base.group_no_one")
    field_name = fields.Char("Technical name", readonly=True)
    field_description = fields.Char("Description", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def write(self, vals):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def unlink(self):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")
