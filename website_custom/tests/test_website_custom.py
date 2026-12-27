"""Synthetic website form and blog compatibility; no real messages or websites."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.addons.website.controllers.form import WebsiteForm
from odoo.addons.website_custom.controllers import website_form


@tagged('post_install', '-at_install')
class TestWebsiteCustomMigration(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Website checks require isolated synthetic lab')
        cls.tag = cls.env['crm.tag'].search([('name', '=', 'Sitio Web')], limit=1)
        if not cls.tag:
            cls.tag = cls.env['crm.tag'].create({'name': 'Sitio Web'})
        cls.lead = cls.env['crm.lead'].with_context(mail_create_nosubscribe=True, tracking_disable=True).create({'name': 'QA contact lead'})
        cls.other = cls.env['crm.lead'].with_context(mail_create_nosubscribe=True, tracking_disable=True).create({'name': 'QA unrelated lead'})

    def _submit(self, response, session, referrer='http://localhost/contactus', model='crm.lead'):
        request = SimpleNamespace(env=self.env, session=session,
                                  httprequest=SimpleNamespace(referrer=referrer))
        with patch.object(website_form, 'request', request), patch.object(WebsiteForm, '_handle_website_form', return_value=response):
            actual = website_form.WebsiteFormInherit()._handle_website_form(model)
        self.assertEqual(actual, response)

    def test_contact_submission_tags_only_current_lead(self):
        self._submit(json.dumps({'id': self.lead.id}), {'form_builder_model_model': 'crm.lead', 'form_builder_id': self.lead.id})
        self.assertIn(self.tag, self.lead.tag_ids)
        self.assertNotIn(self.tag, self.other.tag_ids)

    def test_failed_submission_does_not_mutate_stale_lead(self):
        session = {'form_builder_model_model': 'crm.lead', 'form_builder_id': self.other.id}
        for response in ('false', '{"error": "invalid data"}', '{"error_fields": ["name"]}', 'not JSON'):
            self._submit(response, session)
            self.assertNotIn(self.tag, self.other.tag_ids)
        self._submit(json.dumps({'id': self.lead.id}), session)
        self.assertNotIn(self.tag, self.lead.tag_ids)

    def test_other_page_or_form_not_tagged(self):
        session = {'form_builder_model_model': 'crm.lead', 'form_builder_id': self.lead.id}
        response = json.dumps({'id': self.lead.id})
        self._submit(response, session, referrer='http://localhost/shop')
        self._submit(response, session, model='res.partner')
        self.assertNotIn(self.tag, self.lead.tag_ids)

    def test_menu_anchor_compatibility(self):
        menu = self.env['website.menu'].new({'name': 'QA menu', 'url': '/shop#categories'})
        self.assertEqual(menu.clean_url(), '/shop')
        menu.url = '#top'
        self.assertEqual(menu.clean_url(), '/')

    def test_blog_template_link_render_only(self):
        blog = self.env['blog.blog'].create({'name': 'Blog megatk'})
        post = self.env['blog.post'].create({'name': 'QA Blog Post', 'blog_id': blog.id})
        view = self.env['ir.ui.view']
        for name, url in [('Blog megatk', 'https://www.megatk.net/blog/'), ('QA Meditek', 'https://www.meditekhn.net/blog/')]:
            blog.name = name
            content = str(view._render_template('website_blog.blog_post_template_new_post', {'object': blog, 'post': post, 'slug': self.env['ir.http']._slug}))
            self.assertIn(url, content)
            self.assertIn('Acceder al post', content)
            self.assertIn(post.name, content)