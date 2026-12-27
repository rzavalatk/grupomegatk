# Copyright 2016 ACSONE SA/NV
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).
from odoo import _, api, exceptions, fields, models

from odoo.addons.bus.models.bus import channel_with_db, json_dump
from odoo.addons.web.controllers.utils import clean_action
from odoo.tools import html_sanitize

DEFAULT_MESSAGE = "Default message"

SUCCESS = "success"
DANGER = "danger"
WARNING = "warning"
INFO = "info"
DEFAULT = "default"


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.depends("create_date")
    def _compute_channel_names(self):
        for record in self:
            record.notify_success_channel_name = json_dump(
                channel_with_db(self.env.cr.dbname, record)
            )
            record.notify_danger_channel_name = json_dump(
                channel_with_db(self.env.cr.dbname, record)
            )
            record.notify_warning_channel_name = json_dump(
                channel_with_db(self.env.cr.dbname, record)
            )
            record.notify_info_channel_name = json_dump(
                channel_with_db(self.env.cr.dbname, record)
            )
            record.notify_default_channel_name = json_dump(
                channel_with_db(self.env.cr.dbname, record)
            )

    notify_success_channel_name = fields.Char(compute="_compute_channel_names")
    notify_danger_channel_name = fields.Char(compute="_compute_channel_names")
    notify_warning_channel_name = fields.Char(compute="_compute_channel_names")
    notify_info_channel_name = fields.Char(compute="_compute_channel_names")
    notify_default_channel_name = fields.Char(compute="_compute_channel_names")

    def notify_success(
        self,
        message="Default message",
        title=None,
        sticky=False,
        target=None,
        action=None,
        html=False,
        params=None,
    ):
        title = title or _("Success")
        self._notify_channel(
            SUCCESS, message, title, sticky, target, html, action, params
        )

    def notify_danger(
        self,
        message="Default message",
        title=None,
        sticky=False,
        target=None,
        html=False,
        action=None,
        params=None,
    ):
        title = title or _("Danger")
        self._notify_channel(
            DANGER, message, title, sticky, target, html, action, params
        )

    def notify_warning(
        self,
        message="Default message",
        title=None,
        sticky=False,
        target=None,
        html=False,
        action=None,
        params=None,
    ):
        title = title or _("Warning")
        self._notify_channel(
            WARNING, message, title, sticky, target, html, action, params
        )

    def notify_info(
        self,
        message="Default message",
        title=None,
        sticky=False,
        target=None,
        html=False,
        action=None,
        params=None,
    ):
        title = title or _("Information")
        self._notify_channel(INFO, message, title, sticky, target, html, action, params)

    def notify_default(
        self,
        message="Default message",
        title=None,
        sticky=False,
        target=None,
        html=False,
        action=None,
        params=None,
    ):
        title = title or _("Default")
        self._notify_channel(
            DEFAULT, message, title, sticky, target, html, action, params
        )

    def _notify_channel(
        self,
        type_message=DEFAULT,
        message=DEFAULT_MESSAGE,
        title=None,
        sticky=False,
        target=None,
        html=False,
        action=None,
        params=None,
    ):
        is_admin = self.env.user._is_admin() or self.env.su
        if not is_admin and any(user.id != self.env.uid for user in self):
            raise exceptions.UserError(_("Sending a notification to another user is forbidden."))
        if not target:
            users = self
        elif target._name == 'res.users':
            users = target
        elif target._name == 'res.partner':
            if not is_admin and target != self.env.user.partner_id:
                raise exceptions.UserError(_("Sending a notification to another user is forbidden."))
            users = self.sudo().search([('partner_id', 'in', target.ids), ('active', '=', True)])
        else:
            raise exceptions.UserError(_("Invalid notification recipient."))
        if not is_admin and any(user.id != self.env.uid for user in users):
            raise exceptions.UserError(_("Sending a notification to another user is forbidden."))
        if action:
            action = clean_action(action, self.env)
        bus_message = {
            "type": type_message,
            "message": str(html_sanitize(message)) if html else str(message),
            "title": title,
            "sticky": sticky,
            "html": html,
            "action": action,
            "params": dict(params or []),
        }
        for user in users:
            user._bus_send("web_notify", bus_message)
