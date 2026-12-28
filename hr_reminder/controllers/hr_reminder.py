# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class Reminders(http.Controller):
    @http.route('/hr_reminder/all_reminder', type='jsonrpc', auth='user', methods=['POST'])
    def all_reminder(self):
        return [{'id': r.id, 'name': r.name} for r in request.env['hr.reminder']._active_reminders()]

    @http.route('/hr_reminder/reminder_active', type='jsonrpc', auth='user', methods=['POST'])
    def reminder_active(self, reminder_id=None, **kwargs):
        return request.env['hr.reminder']._active_reminder_payload(reminder_id)
