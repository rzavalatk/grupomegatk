from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestLegacyChatbot(TransactionCase):
    def test_archive_scope_and_no_mutation(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        company=self.env.company
        other=self.env['res.company'].create({'name':'QA chatbot second company'})
        user=new_test_user(self.env,login='qa_legacy_chat_user',groups='base.group_user')
        admin=new_test_user(self.env,login='qa_legacy_chat_admin',groups='base.group_system',company_id=company.id,company_ids=[(6,0,[company.id,other.id])])
        archive=self.env['online.helpdesk']
        self.env.cr.execute("INSERT INTO online_helpdesk (name,company_id,status) VALUES (%s,%s,'finish'),(%s,%s,'finish'),(%s,NULL,'finish') RETURNING id",
                            ('QA own',company.id,'QA other',other.id,'QA unknown'))
        own,foreign,unknown=self.env.cr.fetchall()
        own,foreign,unknown=own[0],foreign[0],unknown[0]
        scope=archive.with_user(admin).with_company(company)
        self.assertEqual(scope.search([('id','in',[own,foreign,unknown])]).ids,[own])
        with self.assertRaises(AccessError):
            archive.with_user(user).browse(own).read(['name'])
        for record in (scope.browse(own),archive.browse(own)):
            with self.assertRaises(AccessError):
                record.write({'name':'changed'})
            with self.assertRaises(AccessError):
                record.send_by_chat_history_mail()
        with self.assertRaises(AccessError):
            archive.create({'name':'forbidden'})
        self.assertFalse(self.env.ref('multi_chatbot_connector.ir_cron_module_online_helpdesk').active)
        self.assertFalse(archive.online_helpdesk_process())


    def test_native_copy_does_not_copy_legacy_state(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        user=new_test_user(self.env,login='qa_chat_original',groups='base.group_user')
        # Simulated old busy flag must remain on the historic user alone.
        self.env.cr.execute("UPDATE res_users SET is_busy=TRUE WHERE id=%s",(user.id,))
        user.invalidate_recordset(['is_busy'])
        self.assertTrue(user.is_busy)
        clone=user.with_context(no_reset_password=True).copy({'login':'qa_chat_clone','name':'QA copy'})
        self.assertFalse(clone.is_busy)
        self.assertTrue(user.is_busy)
        with self.assertRaises(AccessError):
            clone.write({'is_busy':True})
        with self.assertRaises(AccessError):
            self.env['res.users'].create({'login':'qa_chat_injection','name':'QA','is_busy':True})


@tagged('post_install','-at_install')
class TestLegacyChatbotRoutes(HttpCase):
    def test_public_legacy_routes_are_gone(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        for route in ('/get/current/chatbot_connector','/get/current/options/chatbot_connector','/check/lead/post','/user/info','/isuue/category/','/lead/submit'):
            response=self.url_open(route,data={'qa':'synthetic'})
            self.assertEqual(response.status_code,410)
            self.assertEqual(response.json()['error'],'legacy_chatbot_disabled')
            self.assertEqual(response.headers.get('Cache-Control'),'no-store')
