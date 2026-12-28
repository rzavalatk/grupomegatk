##############################################################################
# Copyright (c) 2022 lumitec GmbH (https://www.lumitec.solutions)
# Compatibility adjustments for Odoo 20.
##############################################################################
from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL


class WebsiteVisitor(models.Model):
    _inherit = 'website.visitor'

    # Native Odoo updates the last connection by SQL. A stored compute would
    # silently become stale. Use only existing first/last page-view dates.
    duration = fields.Float('Duración observada (segundos)', compute='_compute_duration')
    set_duration = fields.Boolean('Actividad superior al umbral',
                                 compute='_compute_duration', search='_search_set_duration')

    @api.model
    def _duration_threshold(self):
        raw = self.env['ir.config_parameter'].sudo().get_param('website.visitors.live.duration', '3')
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            return 3

    @api.depends('create_date', 'last_connection_datetime')
    def _compute_duration(self):
        threshold = self._duration_threshold()
        for rec in self:
            first, last = rec.create_date, rec.last_connection_datetime
            rec.duration = max(0, (last - first).total_seconds()) if first and last else 0
            rec.set_duration = rec.duration > threshold

    @api.model
    def _search_set_duration(self, operator, value):
        if operator in ('=', '!='):
            wanted = bool(value) if operator == '=' else not bool(value)
        elif operator in ('in', 'not in'):
            accepted = set(map(bool, value))
            if operator == 'not in':
                accepted = {True, False} - accepted
            if not accepted:
                return Domain.FALSE
            if accepted == {True, False}:
                return Domain.TRUE
            wanted = accepted == {True}
        else:
            return NotImplemented
        query = self._search([])
        positive = SQL(
            'COALESCE(EXTRACT(EPOCH FROM (%s - %s)), 0) > %s',
            SQL.identifier(self._table, 'last_connection_datetime'),
            SQL.identifier(self._table, 'create_date'),
            self._duration_threshold(),
        )
        query.add_where(positive if wanted else SQL('NOT (%s)', positive))
        return Domain('id', 'in', query)

    def calculate_duration(self):
        # Legacy scheduled method: no writes required for nonstored metrics.
        return True

    def _cron_remove_bots(self):
        # Brief visits are not evidence of bots. Disable destructive cleanup.
        # Historical retention is a separate, explicitly authorized policy.
        return True
