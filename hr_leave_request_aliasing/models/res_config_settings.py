from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Retain stored legacy settings; no gateway request uses these as proof.
    alias_prefix = fields.Char(string='Prefijo anterior',config_parameter='hr_holidays.alias_prefix',readonly=True)
    alias_domain = fields.Char(string='Dominio anterior',config_parameter='hr_holidays.alias_domain',readonly=True)
