# Copyright 2015 ABF OSIELL <https://osiell.com>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from psycopg2.extensions import AsIs

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.http import request


class AuditlogHTTPRequest(models.Model):
    _name = "auditlog.http.request"
    _description = "Auditlog - HTTP request log"
    _order = "create_date DESC"

    display_name = fields.Char("Name", compute="_compute_display_name", store=True)
    name = fields.Char("Path")
    root_url = fields.Char("Root URL")
    user_id = fields.Many2one("res.users", string="User")
    http_session_id = fields.Many2one(
        "auditlog.http.session", string="Session", index=True
    )
    user_context = fields.Char("Context")
    log_ids = fields.One2many("auditlog.log", "http_request_id", string="Logs")

    @api.depends("create_date", "name")
    def _compute_display_name(self):
        for httprequest in self:
            create_date = (
                fields.Datetime.from_string(httprequest.create_date)
                or fields.Datetime.now()
            )
            tz_create_date = fields.Datetime.context_timestamp(httprequest, create_date)
            httprequest.display_name = "{} ({})".format(
                httprequest.name or "?", fields.Datetime.to_string(tz_create_date)
            )

    @api.model
    def current_http_request(self):
        return False

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def write(self, vals):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")

    def unlink(self):
        raise AccessError("Legacy audit history is read only in the Odoo 20 candidate.")
