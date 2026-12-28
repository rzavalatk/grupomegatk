# Copyright 2015 ABF OSIELL <https://osiell.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.http import request


class AuditlogtHTTPSession(models.Model):
    _name = "auditlog.http.session"
    _description = "Auditlog - HTTP User session log"
    _order = "create_date DESC"

    display_name = fields.Char("Name", compute="_compute_display_name", store=True)
    name = fields.Char("Session ID", index=True)
    user_id = fields.Many2one("res.users", string="User", index=True)
    http_request_ids = fields.One2many(
        "auditlog.http.request", "http_session_id", string="HTTP Requests"
    )

    @api.depends("create_date", "user_id")
    def _compute_display_name(self):
        for httpsession in self:
            create_date = (
                fields.Datetime.from_string(httpsession.create_date)
                or fields.Datetime.now()
            )
            tz_create_date = fields.Datetime.context_timestamp(httpsession, create_date)
            httpsession.display_name = "{} ({})".format(
                httpsession.user_id and httpsession.user_id.name or "?",
                fields.Datetime.to_string(tz_create_date),
            )

    @api.model
    def current_http_session(self):
        return False

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def write(self, vals):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def unlink(self):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")
