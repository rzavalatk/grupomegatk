# -*- coding: utf-8 -*-

import json

from odoo.addons.website.controllers.form import WebsiteForm
from odoo.http import request


class WebsiteFormInherit(WebsiteForm):

    def _is_contact_page_submission(self):
        referrer = (request.httprequest.referrer or '').lower()
        return any(path in referrer for path in ('/contactus', '/contactenos', '/contacto', '/contact-us'))

    def _assign_website_tag_to_lead(self, lead_id):
        if not lead_id or not self._is_contact_page_submission():
            return
        lead = request.env['crm.lead'].sudo().browse(lead_id)
        if not lead.exists():
            return
        website_tag = request.env['crm.tag'].sudo().search([
            ('name', '=', 'Sitio Web')
        ], limit=1)
        if not website_tag or website_tag in lead.tag_ids:
            return
        lead.write({'tag_ids': [(4, website_tag.id)]})

    def _handle_website_form(self, model_name, **kwargs):
        response = super()._handle_website_form(model_name, **kwargs)
        if model_name != 'crm.lead':
            return response
        # Only tag the record created by this successful form submission.
        # Odoo preserves form_builder_id in the session when validation fails.
        try:
            result = json.loads(response)
        except (TypeError, ValueError):
            return response
        if not isinstance(result, dict):
            return response
        lead_id = result.get('id')
        if (type(lead_id) is int and lead_id > 0
                and request.session.get('form_builder_model_model') == 'crm.lead'
                and request.session.get('form_builder_id') == lead_id):
            self._assign_website_tag_to_lead(lead_id)
        return response
