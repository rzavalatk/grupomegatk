from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestMetadataCandidate(TransactionCase):
    def test_partner_metadata_scope_and_append_only(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        company=self.env.company
        other=self.env['res.company'].create({'name':'QA second audit company'})
        self.assertFalse(company.audit_partner_metadata_enabled)
        company.audit_partner_metadata_enabled=True
        other.audit_partner_metadata_enabled=True
        viewer=new_test_user(self.env,login='qa_audit_viewer',groups='base.group_user,auditlog.group_auditlog_user',company_id=company.id,company_ids=[(6,0,[company.id,other.id])])
        ordinary=new_test_user(self.env,login='qa_audit_ordinary',groups='base.group_user')
        model=self.env['res.partner']
        own=model.create({'name':'QA private placeholder','company_id':company.id})
        foreign=model.with_company(other).create({'name':'QA other placeholder','company_id':other.id})
        own.with_context(auditlog_disabled=True).write({'name':'QA changed secret placeholder'})
        own.read(['name'])
        own.export_data(['name'])
        ids=(own.id,foreign.id)
        own.unlink()
        log=self.env['auditlog.log']
        rows=log.search([('res_id','in',ids),('model_model','=','res.partner')])
        methods=set(rows.filtered(lambda r:r.res_id==ids[0]).mapped('method'))
        self.assertTrue({'create','write','read','export_data','unlink'}.issubset(methods),methods)
        self.assertTrue(all(r.name=='res.partner' and not r.line_ids and not r.http_session_id and not r.http_request_id for r in rows))
        # Historic rows with no established company stay intact but hidden.
        self.env.cr.execute("INSERT INTO auditlog_log (name,model_model,res_id,method) VALUES ('QA historic','res.partner',%s,'read') RETURNING id",(ids[0],))
        historic=self.env.cr.fetchone()[0]
        current=log.with_user(viewer).with_company(company)
        self.assertFalse(current.search([('id','=',historic)]))
        self.assertTrue(log.sudo().browse(historic).exists())
        self.assertTrue(current.search([('res_id','=',ids[0]),('model_model','=','res.partner')]))
        self.assertFalse(current.search([('res_id','=',ids[1]),('model_model','=','res.partner')]))
        with self.assertRaises(AccessError):
            rows.with_user(ordinary).read(['method'])
        with self.assertRaises(AccessError):
            rows.sudo().unlink()
        with self.assertRaises(AccessError):
            rows.sudo().write({'method':'changed'})
        with self.assertRaises(AccessError):
            self.env['auditlog.autovacuum'].autovacuum(0)

    def test_deprecated_detail_view_exists_without_exposing_history(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        self.env.cr.execute("SELECT to_regclass('auditlog_log_line_view')")
        self.assertTrue(self.env.cr.fetchone()[0])
        self.env.cr.execute("INSERT INTO auditlog_log (name,model_model,method) VALUES ('QA old detail','res.partner','write') RETURNING id")
        historic=self.env.cr.fetchone()[0]
        self.env.cr.execute("INSERT INTO auditlog_log_line (log_id,old_value,new_value) VALUES (%s,'QA sensitive old placeholder','QA sensitive new placeholder') RETURNING id",(historic,))
        detail=self.env.cr.fetchone()[0]
        self.env.cr.execute("SELECT count(*) FROM auditlog_log_line_view WHERE id=%s",(detail,))
        self.assertEqual(self.env.cr.fetchone()[0],0)
        self.env.cr.execute("SELECT old_value,new_value FROM auditlog_log_line WHERE id=%s",(detail,))
        self.assertEqual(self.env.cr.fetchone(),('QA sensitive old placeholder','QA sensitive new placeholder'))
        viewer=new_test_user(self.env,login='qa_deprecated_audit_viewer',groups='base.group_user,auditlog.group_auditlog_user')
        with self.assertRaises(AccessError):
            self.env['auditlog.log.line.view'].with_user(viewer).search([])
