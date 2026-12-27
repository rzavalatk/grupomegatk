from odoo import _, api, Command, models
from odoo.addons.auth_signup.models.res_partner import SignupError


class CustomUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def _signup_create_user(self, values):
        # Match the native Odoo 20 website context, not the default company's
        # website. This module deliberately restricts newly registered users.
        website = self.env.website or self.env.website.browse(self.env.context.get('host_id'))
        if not website or not website.company_id:
            raise SignupError(_('A website and its company are required for registration.'))
        company = website.company_id
        values = dict(values)
        partner = self.env['res.partner'].browse(values.get('partner_id'))
        if partner and ((partner.company_id and partner.company_id != company)
                        or (partner.website_id and partner.website_id != website)):
            raise SignupError(_('The invitation belongs to a different website or company.'))
        values.update(company_id=company.id, company_ids=[Command.set(company.ids)], website_id=website.id)
        user = super()._signup_create_user(values)
        # Native website signup uses Command.link on the portal template;
        # prevent inherited companies from leaking into a new site account.
        user.write({'company_id': company.id, 'company_ids': [Command.set(company.ids)], 'website_id': website.id})
        return user
