# -*- coding: utf-8 -*-
###############################################################################
#
#   Copyright (C) 2004-today OpenERP SA (<http://www.openerp.com>)
#   Copyright (C) 2016-today Geminate Consultancy Services (<http://geminatecs.com>).
#
#   This program is free software: you can redistribute it and/or modify
#   it under the terms of the GNU Affero General Public License as
#   published by the Free Software Foundation, either version 3 of the
#   License, or (at your option) any later version.
#
#   This program is distributed in the hope that it will be useful,
#   but WITHOUT ANY WARRANTY; without even the implied warranty of
#   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#   GNU Affero General Public License for more details.
#
#   You should have received a copy of the GNU Affero General Public License
#   along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo import http
from odoo.http import request


class LegacyMultiChatbot(http.Controller):
    # Leave Odoo's native livechat routes untouched. Legacy endpoints no
    # longer accept channel IDs, modify membership, or expose user details.
    @http.route(['/get/current/chatbot_connector','/get/current/options/chatbot_connector',
                 '/check/lead/post','/user/info','/isuue/category/','/lead/submit'],
                type='http', auth='none', methods=['GET','POST'], csrf=False)
    def legacy_chatbot_disabled(self, **kwargs):
        return request.make_json_response({'error':'legacy_chatbot_disabled'},
                                          status=410, headers=[('Cache-Control','no-store')])
