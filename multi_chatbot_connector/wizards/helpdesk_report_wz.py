from odoo.exceptions import AccessError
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
from odoo import models, fields, api, _
from datetime import datetime,timedelta
from odoo.tools import DEFAULT_SERVER_DATE_FORMAT as DF
from odoo.tools import DEFAULT_SERVER_DATE_FORMAT
from calendar import monthrange
from collections import OrderedDict
import time

class ReportMonthChannelTemplate(models.AbstractModel):
    _name = 'report.multi_chatbot_connector.report_month_channel_template'
    _description = "description"

    #@api.multi
    def months_between(self, start, end):
        months = []
        cursor = datetime.strptime(str(start), DEFAULT_SERVER_DATE_FORMAT)
        while cursor < datetime.strptime(str(end), DEFAULT_SERVER_DATE_FORMAT):
            if cursor.month not in months:
                months.append((str(cursor.year)+'-'+str(cursor.month)+'-01', str(cursor.year)+'-'+ str(cursor.month)+'-'+str(monthrange(cursor.year, cursor.month)[1])))
            cursor += timedelta(weeks=1)
        return OrderedDict((m, True) for m in months).keys()

    #@api.model
    def _get_report_values(self, docids, data=None):
        raise AccessError("Legacy chatbot workflow is disabled in the Odoo 20 candidate.")

class ReportManagerChannelTemplate(models.AbstractModel):
    _name = 'report.multi_chatbot_connector.report_manager_channel_template'
    _description = "description"

    #@api.multi
    def months_between(self, start, end):
        months = []
        cursor = datetime.strptime(str(start), DEFAULT_SERVER_DATE_FORMAT)
        while cursor < datetime.strptime(str(end), DEFAULT_SERVER_DATE_FORMAT):
            if cursor.month not in months:
                months.append((str(cursor.year)+'-'+str(cursor.month)+'-01', str(cursor.year)+'-'+ str(cursor.month)+'-'+str(monthrange(cursor.year, cursor.month)[1])))
            cursor += timedelta(weeks=1)
        return OrderedDict((m, True) for m in months).keys()

    #@api.model
    def _get_report_values(self, docids, data=None):
        raise AccessError("Legacy chatbot workflow is disabled in the Odoo 20 candidate.")

class OnlineHelpdeskWz(models.TransientModel):
    _name = 'online.helpdesk.wz'
    _description = "description"

    is_channel = fields.Boolean('Channel(s)')
    status = fields.Selection([('new','New'),('working','In Progress'),('finish','Finish')], default='finish')
    from_date = fields.Date('From Date', default=lambda *a: fields.Datetime.to_string(fields.Datetime.now()))
    to_date = fields.Date('To Date', default=time.strftime('%Y-%m-28'))
    by_periods = fields.Selection([('m','Months'),('y','Year')],'By Period', default='m')
    year = fields.Selection([(str(num), str(num)) for num in range( ((datetime.now().year)-10),((datetime.now().year)+1) )], string='Year(s)')
    channel_id = fields.Many2one('im_livechat.channel', 'Channel')
    channel_ids = fields.Many2many('im_livechat.channel', 'wz_im_livechat_channel_rels', 'helpdesk_id', 'channel_id', string='Channel(s)')
    user_ids = fields.Many2many('res.users', 'res_users_rels', 'helpdesk_id', 'user_id', string='User(s)')
    typee = fields.Selection([('is_self','Self'),('is_manager','Manager')], 'Evaluation', default='is_manager')

    @api.onchange('channel_ids')
    def on_channel_ids(self):
        raise AccessError("Legacy chatbot workflow is disabled in the Odoo 20 candidate.")

    #@api.multi
    def print_report(self):
        raise AccessError("Legacy chatbot workflow is disabled in the Odoo 20 candidate.")

    #@api.multi
    def print_self_report(self):
        raise AccessError("Legacy chatbot workflow is disabled in the Odoo 20 candidate.")
