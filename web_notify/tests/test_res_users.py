# Copyright 2016 ACSONE SA/NV
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

import json

from odoo import SUPERUSER_ID, exceptions
from odoo.tests import tagged
from odoo.tests.common import new_test_user
from odoo.tests import common

from ..models.res_users import DANGER, DEFAULT, INFO, SUCCESS, WARNING


@tagged("post_install", "-at_install")
class TestResUsers(common.TransactionCase):
    def setUp(self):
        super().setUp()
        if not self.env.cr.dbname.startswith("grupomegatk-codex-odoo20-parallel-20261224-"):
            raise AssertionError("Bus notification tests require isolated synthetic lab")
        self.synthetic_env = self.env(context=dict(self.env.context, no_reset_password=True))
        self.other_user = new_test_user(self.synthetic_env, login="synthetic_web_notice_user", groups="base.group_user")

    def test_notify_success(self):
        bus_bus = self.env["bus.bus"]
        domain = [("channel", "=", self.env.user.notify_success_channel_name)]
        existing = bus_bus.search(domain)
        test_msg = {
            "message": "message",
            "title": "title",
            "sticky": True,
            "html": False,
            "action": None,
            "params": {},
        }
        self.env.user.notify_success(**test_msg)
        self.env.cr.precommit.run()  # trigger the creation of bus.bus records
        news = bus_bus.search(domain) - existing
        self.assertEqual(1, len(news))
        test_msg.update({"type": SUCCESS})
        payload = json.loads(news.message)["payload"]
        self.assertDictEqual(test_msg, payload)

    def test_notify_danger(self):
        bus_bus = self.env["bus.bus"]
        domain = [("channel", "=", self.env.user.notify_danger_channel_name)]
        existing = bus_bus.search(domain)
        test_msg = {
            "message": "message",
            "title": "title",
            "sticky": True,
            "html": False,
            "action": None,
            "params": {},
        }
        self.env.user.notify_danger(**test_msg)
        self.env.cr.precommit.run()
        news = bus_bus.search(domain) - existing
        self.assertEqual(1, len(news))
        test_msg.update({"type": DANGER})
        payload = json.loads(news.message)["payload"]
        self.assertDictEqual(test_msg, payload)

    def test_notify_warning(self):
        bus_bus = self.env["bus.bus"]
        domain = [("channel", "=", self.env.user.notify_warning_channel_name)]
        existing = bus_bus.search(domain)
        test_msg = {
            "message": "message",
            "title": "title",
            "sticky": True,
            "html": False,
            "action": None,
            "params": {},
        }
        self.env.user.notify_warning(**test_msg)
        self.env.cr.precommit.run()
        news = bus_bus.search(domain) - existing
        self.assertEqual(1, len(news))
        test_msg.update({"type": WARNING})
        payload = json.loads(news.message)["payload"]
        self.assertDictEqual(test_msg, payload)

    def test_notify_info(self):
        bus_bus = self.env["bus.bus"]
        domain = [("channel", "=", self.env.user.notify_info_channel_name)]
        existing = bus_bus.search(domain)
        test_msg = {
            "message": "message",
            "title": "title",
            "sticky": True,
            "html": False,
            "action": None,
            "params": {},
        }
        self.env.user.notify_info(**test_msg)
        self.env.cr.precommit.run()
        news = bus_bus.search(domain) - existing
        self.assertEqual(1, len(news))
        test_msg.update({"type": INFO})
        payload = json.loads(news.message)["payload"]
        self.assertDictEqual(test_msg, payload)

    def test_notify_default(self):
        bus_bus = self.env["bus.bus"]
        domain = [("channel", "=", self.env.user.notify_default_channel_name)]
        existing = bus_bus.search(domain)
        test_msg = {
            "message": "message",
            "title": "title",
            "sticky": True,
            "html": False,
            "action": None,
            "params": {},
        }
        self.env.user.notify_default(**test_msg)
        self.env.cr.precommit.run()
        news = bus_bus.search(domain) - existing
        self.assertEqual(1, len(news))
        test_msg.update({"type": DEFAULT})
        payload = json.loads(news.message)["payload"]
        self.assertDictEqual(test_msg, payload)

    def test_notify_many(self):
        second_user = new_test_user(self.synthetic_env, login="synthetic_web_notice_second", groups="base.group_user")
        users = self.other_user | second_user
        self.assertTrue(all(users.mapped("active")))
        values = {'message': 'Synthetic two-recipient notification'}
        channels = users.mapped('notify_warning_channel_name')
        bus = self.env['bus.bus']
        existing = bus.search([('channel', 'in', channels)])
        self.env.user.notify_warning(target=users.partner_id, **values)
        self.env.cr.precommit.run()
        news = bus.search([('channel', 'in', channels)]) - existing
        self.assertEqual(set(news.mapped('channel')), set(channels))
        self.assertEqual(len(news), 2)

    def test_inactive_partner_recipient_not_notified(self):
        self.other_user.active = False
        channel = self.other_user.notify_warning_channel_name
        bus = self.env['bus.bus']
        existing = bus.search([('channel', '=', channel)])
        self.env.user.notify_warning(target=self.other_user.partner_id, message='Synthetic inactive target')
        self.env.cr.precommit.run()
        self.assertFalse(bus.search([('channel', '=', channel)]) - existing)

    def test_notify_other_user(self):
        other_user = self.other_user
        other_user_model = self.env["res.users"].with_user(other_user)
        with self.assertRaises(exceptions.UserError):
            other_user_model.browse(self.env.uid).notify_info(message="hello")

        # This method for SUPER user
        other_user = self.other_user
        other_user_model = self.env["res.users"].with_user(other_user)
        with self.assertRaises(exceptions.UserError):
            other_user_model.browse(SUPERUSER_ID).notify_info(message="hello")

    def test_notify_admin_allowed_other_user(self):
        other_user = self.other_user
        other_user.notify_info(message="hello")

    def test_explicit_target_cannot_bypass_recipient_restriction(self):
        user = self.other_user.with_user(self.other_user)
        with self.assertRaises(exceptions.UserError):
            user.notify_warning(target=self.env.user.partner_id, message="Blocked")
        with self.assertRaises(exceptions.UserError):
            user.notify_warning(target=self.env.user, message="Blocked")

    def test_html_payload_removes_script(self):
        domain = [("channel", "=", self.env.user.notify_info_channel_name)]
        bus_bus=self.env["bus.bus"]
        existing=bus_bus.search(domain)
        self.env.user.notify_info(message="<script>bad()</script><b>QA</b>", html=True)
        self.env.cr.precommit.run()
        payload=json.loads((bus_bus.search(domain)-existing).message)["payload"]
        self.assertNotIn("<script",payload["message"])
        self.assertIn("QA",payload["message"])
