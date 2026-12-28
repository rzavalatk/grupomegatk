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
from odoo import api, fields, models
from odoo.exceptions import AccessError

SYSTEM = 'base.group_system'
HISTORY = 'Legacy chatbot functionality is not available in the Odoo 20 candidate.'


class LegacyArchive(models.AbstractModel):
    _name = 'multi.chatbot.legacy.archive'
    _description = 'Read-only historic chatbot records'

    @api.model_create_multi
    def create(self, vals_list):
        raise AccessError(HISTORY)

    def write(self, vals):
        raise AccessError(HISTORY)

    def unlink(self):
        raise AccessError(HISTORY)


class ResCompanyBot(models.Model):
    _inherit = 'res.company'
    chain_of_bots = fields.One2many('chain.bots', 'company_id', groups=SYSTEM, readonly=True)

    def _chain_response(self, msg):
        return False


class ChainOfBots(models.Model):
    _name = 'chain.bots'
    _inherit = 'multi.chatbot.legacy.archive'
    _description = 'Historic bot chain'
    _order = 'sequence'
    company_id = fields.Many2one('res.company', readonly=True)
    sequence = fields.Integer(readonly=True)
    # The old chat.bots target is absent from this repository. Preserve the
    # integer reference, never guess a native chatbot.script ID.
    chatbot = fields.Integer(readonly=True, groups=SYSTEM, copy=False)


class ImLivechatMultiChannel(models.Model):
    _inherit = 'im_livechat.channel'
    multi_chatbot = fields.Boolean(readonly=True, groups=SYSTEM, copy=False)
    company_id = fields.Many2one('res.company', readonly=True, groups=SYSTEM, copy=False)
    bot_default_reply = fields.Char(readonly=True, groups=SYSTEM, copy=False)
    mailing_list_id = fields.Many2one('mailing.list', readonly=True, groups=SYSTEM, copy=False)
    issue_category = fields.Many2one('online.help.category', readonly=True, groups=SYSTEM, copy=False)
    timer = fields.Char(readonly=True, groups=SYSTEM, copy=False)
    _legacy_bot_fields = frozenset(('multi_chatbot','company_id','bot_default_reply','mailing_list_id','issue_category','timer'))

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get(key) for vals in vals_list for key in self._legacy_bot_fields):
            raise AccessError(HISTORY)
        # Native copy and signup can supply empty defaults; never clone a
        # legacy configuration into a new channel.
        return super().create([{k:v for k,v in vals.items() if k not in self._legacy_bot_fields} for vals in vals_list])

    def write(self, vals):
        if self._legacy_bot_fields.intersection(vals):
            raise AccessError(HISTORY)
        return super().write(vals)

    def action_operators_user(self):
        raise AccessError(HISTORY)

    def get_mail_channel_by_id(self, mail_channel_id, mail_id):
        raise AccessError(HISTORY)

    def get_currnet_user_compnay_id(self):
        return self.env.company.id


class OnlineHelpdesk(models.Model):
    _name = 'online.helpdesk'
    _inherit = 'multi.chatbot.legacy.archive'
    _order = 'create_date desc'
    _description = 'Historic online support'
    status = fields.Selection([('new','New'),('working','In Progress'),('finish','Finish')])
    name = fields.Char()
    email = fields.Char()
    note = fields.Text()
    user_id = fields.Many2one('res.users')
    issue_category = fields.Many2one('online.help.category')
    maill_channel_id = fields.Many2one('discuss.channel')
    rating = fields.Selection([('0','No Feedback'),('1','Fair'),('5','Very Good'),('10','Excellent')])
    company_id = fields.Many2one('res.company')
    previous_reply = fields.Char()

    def online_helpdesk_process(self, cron_mode=True):
        return False

    def send_by_chat_history_mail(self):
        raise AccessError(HISTORY)

    def action_schedule_meeting(self):
        raise AccessError(HISTORY)

    def action_talk_to_client(self):
        raise AccessError(HISTORY)


class MailChannelMulti(models.Model):
    _inherit = 'discuss.channel'
    helpdesk_lead_id = fields.Many2one('online.helpdesk', readonly=True, groups=SYSTEM, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('helpdesk_lead_id') for vals in vals_list):
            raise AccessError(HISTORY)
        return super().create([{k:v for k,v in vals.items() if k != 'helpdesk_lead_id'} for vals in vals_list])

    def write(self, vals):
        if 'helpdesk_lead_id' in vals:
            raise AccessError(HISTORY)
        return super().write(vals)

    def chat_order_desc(self):
        raise AccessError(HISTORY)


class OnlineHelpCategory(models.Model):
    _name = 'online.help.category'
    _inherit = 'multi.chatbot.legacy.archive'
    _description = 'Historic support category'
    name = fields.Char()


class ResUsersMulti(models.Model):
    _inherit = 'res.users'
    issue_category = fields.Many2one('online.help.category', readonly=True, groups=SYSTEM, copy=False)
    is_busy = fields.Boolean(readonly=True, groups=SYSTEM, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        legacy = {'issue_category','is_busy'}
        if any(vals.get(key) for vals in vals_list for key in legacy):
            raise AccessError(HISTORY)
        return super().create([{k:v for k,v in vals.items() if k not in legacy} for vals in vals_list])

    def write(self, vals):
        if {'issue_category','is_busy'}.intersection(vals):
            raise AccessError(HISTORY)
        return super().write(vals)


class ResConfigSettingsInheritMulti(models.TransientModel):
    _inherit = 'res.config.settings'
    is_chain_of_bot = fields.Boolean(readonly=True, groups=SYSTEM, copy=False)
