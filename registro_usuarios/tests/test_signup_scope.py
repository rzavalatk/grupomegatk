from odoo import Command
from odoo.addons.auth_signup.models.res_partner import SignupError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSignupScope(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.company_a = cls.env.company
        cls.company_b = cls.env['res.company'].create({'name': 'QA signup B'})
        cls.site_a = cls.env['website'].create({'name': 'QA signup A', 'company_id': cls.company_a.id, 'auth_signup_uninvited': 'b2c'})
        cls.site_b = cls.env['website'].create({'name': 'QA signup B', 'company_id': cls.company_b.id, 'auth_signup_uninvited': 'b2c'})

    def _users(self, site):
        return self.env['res.users'].sudo().with_context(host_id=site.id, no_reset_password=True, tracking_disable=True, mail_create_nosubscribe=True)

    def test_new_accounts_stay_with_website_company(self):
        for site in (self.site_a, self.site_b):
            login = 'qa-signup-%s@example.invalid' % site.id
            users = self._users(site)
            user = users._signup_create_user({'name': 'QA Portal', 'login': login, 'email': login})
            self.assertEqual(user.company_id, site.company_id)
            self.assertEqual(user.company_ids, site.company_id)
            self.assertEqual(user.website_id, site)
            self.assertTrue(user._is_portal())
            other = self.site_b if site == self.site_a else self.site_a
            self.assertFalse(self._users(other).search(users.with_context(host_id=other.id)._get_login_domain(login)))

    def test_invitation_for_other_company_refused(self):
        partner = self.env['res.partner'].create({'name': 'QA invited', 'company_id': self.company_b.id, 'website_id': self.site_b.id})
        with self.assertRaises(SignupError):
            self._users(self.site_a)._signup_create_user({'login': 'qa-mismatch@example.invalid', 'partner_id': partner.id})
        self.assertFalse(partner.user_ids)

    def test_missing_website_refused(self):
        with self.assertRaises(SignupError):
            self.env['res.users'].sudo().with_context(host_id=False)._signup_create_user({'name': 'QA missing', 'login': 'qa-no-host@example.invalid'})
