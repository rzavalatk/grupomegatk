from odoo import fields, models


class AuditlogLogLineView(models.Model):
    _name = "auditlog.log.line.view"
    _inherit = "auditlog.log.line"
    _description = "Auditlog - Log details (fields updated)"
    _auto = False
    _log_access = True

    name = fields.Char()
    model_id = fields.Many2one("ir.model")
    model_name = fields.Char()
    model_model = fields.Char()
    res_id = fields.Integer()
    user_id = fields.Many2one("res.users")
    method = fields.Char()
    http_session_id = fields.Many2one(
        "auditlog.http.session", string="Session", index=True
    )
    http_request_id = fields.Many2one(
        "auditlog.http.request", string="HTTP Request", index=True
    )
    log_type = fields.Selection(
        selection=lambda r: r.env["auditlog.rule"]._fields["log_type"].selection,
        string="Type",
    )

    def _select_query(self):
        return """
            alogl.id,
            alogl.create_date,
            alogl.create_uid,
            alogl.write_uid,
            alogl.write_date,
            alogl.field_id,
            alogl.log_id,
            NULL::text AS old_value,
            NULL::text AS new_value,
            NULL::text AS old_value_text,
            NULL::text AS new_value_text,
            alogl.field_name,
            alogl.field_description,
            alog.name,
            alog.model_id,
            alog.model_name,
            alog.model_model,
            alog.res_id,
            alog.user_id,
            alog.method,
            NULL::integer AS http_session_id,
            NULL::integer AS http_request_id,
            alog.log_type
        """

    def _from_query(self):
        return """
            auditlog_log_line alogl
            JOIN auditlog_log alog ON alog.id = alogl.log_id
        """

    @property
    def _table_query(self):
        # Historical field-value detail is intentionally unavailable in the candidate.
        # Raw source rows are retained unchanged for an authorized historical audit.
        return f"SELECT {self._select_query()} FROM {self._from_query()} WHERE FALSE"

    def init(self):
        # Odoo 20 validates a physical relation even for this deprecated query model.
        # Never drop/replace an existing historical relation or underlying source table.
        self.env.cr.execute("SELECT to_regclass('auditlog_log_line_view')")
        if not self.env.cr.fetchone()[0]:
            self.env.cr.execute("CREATE VIEW auditlog_log_line_view AS " + self._table_query)
