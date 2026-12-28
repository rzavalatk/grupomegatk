from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestCronsGuard20(TransactionCase):
    def test_crons_inactive_and_no_direct_send(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cron_ids=['ir_cron_notify_date_due_invoices','ir_cron_notify_due_invoices','cierre_diario_send_email','cierre_diario_cxc_send_email','product_report_send_email']
        for xid in cron_ids:
            self.assertFalse(self.env.ref(f'crons_mega.{xid}').active)
        before=self.env['mail.mail'].search_count([])
        for model,method in [('account.move','notify_due_invoices'),('account.move','notify_date_due_invoices'),('account.cierre','cron_eject'),('account.cierre.cxc','cron_eject'),('product.report','cron_eject'),('orderpoint.review.rules','cron_eject'),('stock.lot','review_date_expired'),('account.cierre.mail','obtener_mail')]:
            with self.assertRaises(UserError):
                getattr(self.env[model],method)()
        self.assertEqual(self.env['mail.mail'].search_count([]),before)

    def test_preview_domain_and_no_cross_company_history(self):
        a=self.env.company
        b=self.env['res.company'].create({'name':'QA cron B'})
        manager=new_test_user(self.env,login='qa_cron_mgr',groups='account.group_account_manager,base.group_multi_company',company_id=a.id,company_ids=[Command.set([a.id,b.id])])
        worker=new_test_user(self.env,login='qa_cron_worker',groups='base.group_user',company_id=a.id,company_ids=[Command.set(a.ids)])
        model=self.env['account.move'].with_user(manager).with_context(allowed_company_ids=[a.id,b.id])
        domain=model._megatk_due_domain('upcoming',fields.Date.today())
        self.assertIn(('company_id','=',a.id),domain)
        self.assertIn(('amount_residual','>',0),domain)
        self.assertIn(('state','=','posted'),domain)
        self.assertIn(('move_type','=','out_invoice'),domain)
        other=model.with_context(allowed_company_ids=[b.id,a.id])
        self.assertIn(('company_id','=',b.id),other._megatk_due_domain('overdue'))
        with self.assertRaises(AccessError):
            model.with_user(worker).with_context(allowed_company_ids=a.ids)._megatk_due_domain('upcoming')
        record=self.env['account.cierre'].with_company(b).create({'company_id':b.id,'region':'Tegucigalpa','date':fields.Date.today()})
        historical=self.env['account.cierre'].with_user(manager).with_context(allowed_company_ids=[a.id,b.id])
        self.assertFalse(historical.search([('id','=',record.id)]))
        with self.assertRaises(AccessError): historical.browse(record.id).read(['date'])
        with self.assertRaises(AccessError),self.cr.savepoint(): historical.create({'company_id':a.id,'region':'Tegucigalpa','date':fields.Date.today()})
