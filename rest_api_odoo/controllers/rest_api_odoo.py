# -*- coding: utf-8 -*-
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
import json
import logging
from odoo import http
from odoo.http import request


class LegacyRestApi(http.Controller):
    @http.route(['/send_request', '/odoo_connect'], type='http', auth='none',
                methods=['GET','POST','PUT','PATCH','DELETE','OPTIONS'], csrf=False)
    def legacy_rest_disabled(self, **kw):
        # Never read, log, accept or generate credentials on the legacy routes.
        # Native scoped APIs require a separate integration/authorization review.
        return request.make_json_response(
            {'error':'legacy_api_disabled',
             'message':'Legacy API suspended until native scoped integration is validated.'},
            status=410, headers=[('Cache-Control','no-store')])
