from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestLegacyAPIConfig(TransactionCase):
    def test_legacy_keys_and_config_cannot_be_exposed_or_modified(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        user=new_test_user(self.env,login='qa_legacy_api_user',groups='base.group_user')
        config=self.env['connection.api']
        # Seed an entirely fictitious configuration to represent a historical row.
        self.env.cr.execute("INSERT INTO connection_api (model_id,is_get,is_post,is_put,is_delete) VALUES (%s,TRUE,TRUE,TRUE,TRUE) RETURNING id",
            (self.env.ref('base.model_res_partner').id,))
        record=config.browse(self.env.cr.fetchone()[0])
        self.assertTrue(record.is_get)
        with self.assertRaises(AccessError):
            record.with_user(user).read(['is_get'])
        with self.assertRaises(AccessError):
            config.create({'model_id':self.env.ref('base.model_res_partner').id})
        with self.assertRaises(AccessError):
            record.write({'is_delete':False})
        with self.assertRaises(AccessError):
            record.unlink()
        with self.assertRaises(AccessError):
            user.with_user(user).generate_api(user.login)
        with self.assertRaises(AccessError):
            user.with_user(user).read(['api_key'])
        self.assertFalse(self.env.ref('rest_api_odoo.view_users_form').active)


@tagged('post_install','-at_install')
class TestLegacyAPIHttp(HttpCase):
    def test_old_routes_return_gone_without_credentials(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        for route in ('/odoo_connect','/send_request'):
            response=self.url_open(route)
            self.assertEqual(response.status_code,410)
            self.assertEqual(response.json().get('error'),'legacy_api_disabled')
            response=self.url_open(route,data={'qa':'synthetic-no-credentials'})
            self.assertEqual(response.status_code,410)
            self.assertEqual(response.json().get('error'),'legacy_api_disabled')
            self.assertEqual(response.headers.get('Cache-Control'),'no-store')
