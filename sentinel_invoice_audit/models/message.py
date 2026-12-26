"""Pure-read invoice chatter projection with native parent and field access checks."""
from odoo import api, fields, models, tools
from odoo.fields import Domain


class AuditMessage(models.Model):
    _name = 'sentinel.invoice.audit.message'
    _description = 'Read-only native invoice messages and tracked changes'
    _auto = False
    _order = 'id'
    _rec_name = 'invoice_name'

    source_message_id = fields.Integer(readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    invoice_res_id = fields.Integer(readonly=True)
    invoice_name = fields.Char(readonly=True)
    message_date = fields.Datetime(readonly=True)
    created_at = fields.Datetime(readonly=True)
    creator_uid = fields.Integer(readonly=True)
    author_partner_id = fields.Integer(readonly=True)
    message_type = fields.Char(readonly=True)
    subtype_res_id = fields.Integer(readonly=True)
    body = fields.Html(readonly=True)
    tracking_details = fields.Json(compute='_compute_tracking_details')
    attribution = fields.Json(compute='_compute_tracking_details')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute('''
            CREATE VIEW sentinel_invoice_audit_message AS
            SELECT message.id, message.id AS source_message_id,
                   invoice.company_id, invoice.id AS invoice_res_id,
                   invoice.name AS invoice_name, message.date AS message_date,
                   message.create_date AS created_at, message.create_uid AS creator_uid,
                   message.author_id AS author_partner_id, message.message_type,
                   message.subtype_id AS subtype_res_id,
                   CASE WHEN message.message_type = 'tracking' THEN NULL ELSE message.body END AS body
            FROM mail_message message
            JOIN account_move invoice ON message.model = 'account.move' AND message.res_id = invoice.id
            WHERE invoice.company_id IN (8,9)
        ''')

    @api.model
    def _access_domain(self, operation):
        # Core 20 read/fetch may consult the access domain after a search misses.
        # Native mail._search without a limit uses a SQL query on this model.
        base = super()._access_domain(operation)
        if operation != 'read' or self.env.su or base.is_false():
            return base
        invoice_query = self.env['account.move']._search([('company_id', 'in', [8, 9])], active_test=False)
        message_query = self.env['mail.message']._search([
            ('model', '=', 'account.move'), ('res_id', 'in', invoice_query),
        ], active_test=False)
        return Domain.AND([base, [('invoice_res_id', 'in', invoice_query),
                                  ('source_message_id', 'in', message_query)]])

    def _search(self, domain, offset=0, limit=None, order=None, *, active_test=True, bypass_access=False):
        invoice_query = self.env['account.move']._search([('company_id', 'in', [8, 9])])
        scoped_domain = Domain.AND([domain, [('invoice_res_id', 'in', invoice_query)]])
        # Native mail.message._search materializes matching rows in Python to
        # apply its document/recipient rules. Never call it on the whole ledger.
        # Bound candidates FIRST, then retain native checks and allowed-row
        # pagination. Do not let an inaccessible candidate end a page early.
        batch_size, scan_limit = 200, 10000
        accepted, scanned = [], 0
        needed = offset + limit if limit else None
        while scanned < scan_limit:
            candidate_query = super()._search(
                scoped_domain, offset=scanned, limit=batch_size, order=order,
                active_test=active_test, bypass_access=False)
            candidates = candidate_query.get_result_ids()
            if not candidates:
                break
            readable = set(self.env['mail.message']._search([
                ('id', 'in', list(candidates)), ('model', '=', 'account.move'),
            ]).get_result_ids())
            accepted.extend(message_id for message_id in candidates if message_id in readable)
            scanned += len(candidates)
            if needed is not None and len(accepted) >= needed:
                break
            if len(candidates) < batch_size:
                break
        else:
            from odoo.exceptions import UserError
            raise UserError('Acote las fechas o las facturas del historial: se alcanzó el límite seguro de candidatos.')
        selected = accepted[offset:needed] if needed is not None else accepted[offset:]
        return super()._search(Domain.AND([scoped_domain, [('id', 'in', selected)]]),
                               offset=0, limit=None, order=order,
                               active_test=active_test, bypass_access=False)

    @api.depends('source_message_id')
    def _compute_tracking_details(self):
        self.check_access('read')
        for row in self:
            message = self.env['mail.message'].browse(row.source_message_id)
            # Odoo 20 renders tracking values into mail.message.body, rather than
            # preserving the former mail.tracking.value field-level records.
            # Do not infer field names/permissions from rendered HTML: redact the
            # tracking body in the SQL view, and return explicit unavailability.
            is_tracking = message.message_type == 'tracking'
            row.tracking_details = {
                'source': 'mail.message.body',
                'values': [],
                'withheld_count': None if is_tracking else 0,
                'tracking_body_withheld': is_tracking,
                'field_visibility_checked': False,
                'historical_completeness': 'not_proven',
                'note': ('Rendered tracking withheld because field visibility cannot be proven.'
                         if is_tracking else 'No separate structured tracking values in Odoo 20.'),
            }
            row.attribution = {
                'source': 'native_message_metadata',
                'creator_uid': message.create_uid.id,
                'author_partner_id': message.author_id.id,
                'executor_proven': False,
                'historical_payment_terms_at_posting': 'unknown_without_explicit_contemporaneous_evidence',
                'manual_or_automatic': 'unknown',
                'timezone': 'UTC',
            }
