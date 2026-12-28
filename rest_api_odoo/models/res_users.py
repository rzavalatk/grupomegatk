# -*- coding:utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2024-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Ayana KP (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Preserve the old column for controlled rotation/migration; do not expose
    # it on a view or use it as authentication. Never generate new legacy keys.
    api_key = fields.Char(string='Legacy API key (disabled)', readonly=True, copy=False,
                          groups='base.group_no_one', prefetch=False)

    def generate_api(self, username):
        raise AccessError(_('Legacy API key generation is disabled.'))

    @api.model_create_multi
    def create(self, vals_list):
        if any('api_key' in vals for vals in vals_list):
            raise AccessError(_('Legacy API keys are no longer writable.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'api_key' in vals:
            raise AccessError(_('Legacy API keys are no longer writable.'))
        return super().write(vals)
