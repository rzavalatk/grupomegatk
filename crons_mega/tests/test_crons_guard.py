from datetime import timedelta
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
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


@tagged('post_install','-at_install')
class TestDuePreviewSynthetic20(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.day=fields.Date.today()
        cls.a=cls.company_data['company']
        cls.other_data=cls.setup_other_company(name='Synthetic due company B')
        cls.b=cls.other_data['company']
        cls.env.user.sudo().write({'company_ids':[Command.link(cls.b.id)]})
        for xid in ('sar.sar_fiscal_seq_user','fields_megatk.factura_credito_manager','precios_megatk.usuario_lista_precio_megatk'):
            role=cls.env.ref(xid,raise_if_not_found=False)
            if role:
                cls.env.user.sudo().write({'group_ids':[Command.link(role.id)]})
        cls.manager=new_test_user(cls.env,login='synthetic_due_manager',
            groups='account.group_account_manager,base.group_multi_company',
            company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])

    def _invoice(self, offset, data=None, move_type='out_invoice', post=True):
        data=data or self.company_data
        company=data['company']
        partner=self.env['res.partner'].with_company(company).create({
            'name':'Synthetic due customer','company_id':company.id,
            'property_account_receivable_id':data['default_account_receivable'].id,
            'property_account_payable_id':data['default_account_payable'].id})
        invoice=self.env['account.move'].with_company(company).create({
            'company_id':company.id,'move_type':move_type,'partner_id':partner.id,
            'journal_id':data['default_journal_sale'].id,
            'invoice_date':self.day-timedelta(days=10),
            'invoice_date_due':self.day+timedelta(days=offset),'invoice_payment_term_id':False,
            'invoice_line_ids':[Command.create({'name':'Synthetic due item',
                'account_id':data['default_account_revenue'].id,
                'quantity':1,'price_unit':100,'tax_ids':[Command.clear()]})]})
        if post:
            invoice.action_post()
        self.assertEqual(invoice.invoice_date_due,self.day+timedelta(days=offset))
        return invoice

    def test_due_preview_real_posted_synthetic_records(self):
        upcoming=self._invoice(5)
        overdue=self._invoice(-1)
        self._invoice(4)
        self._invoice(6)
        self._invoice(0)
        self._invoice(-1,post=False)
        self._invoice(-1,move_type='out_refund')
        foreign=self._invoice(-1,data=self.other_data)
        settled=self._invoice(-1)
        # Synthetic reconciled offset, without a bank payment or outgoing mail.
        recv=settled.line_ids.filtered(lambda l:l.account_id.account_type=='asset_receivable')
        offset=self.env['account.move'].with_company(self.a).create({
            'move_type':'entry','company_id':self.a.id,
            'journal_id':self.company_data['default_journal_misc'].id,'date':self.day,
            'line_ids':[Command.create({'account_id':recv.account_id.id,'partner_id':settled.partner_id.id,
                'name':'Synthetic settlement','credit':100,'debit':0}),
                Command.create({'account_id':self.company_data['default_account_revenue'].id,
                'name':'Synthetic counterpart','debit':100,'credit':0})]})
        offset.action_post()
        (recv|offset.line_ids.filtered(lambda l:l.account_id==recv.account_id)).reconcile()
        self.assertAlmostEqual(settled.amount_residual,0)
        Model=self.env['account.move'].with_user(self.manager).with_context(allowed_company_ids=[self.a.id,self.b.id])
        candidates=Model.search(Model._megatk_due_domain('upcoming',self.day))
        self.assertIn(upcoming,candidates)
        self.assertNotIn(overdue,candidates)
        overdue_rows=Model.search(Model._megatk_due_domain('overdue',self.day))
        self.assertIn(overdue,overdue_rows)
        self.assertNotIn(settled,overdue_rows)
        self.assertNotIn(foreign,overdue_rows)
        self.assertTrue(all(r.company_id==self.a and r.state=='posted' and r.move_type=='out_invoice'
            and r.amount_residual>0 and r.invoice_date_due<self.day for r in overdue_rows))
        other=Model.with_context(allowed_company_ids=[self.b.id,self.a.id])
        self.assertIn(foreign,other.search(other._megatk_due_domain('overdue',self.day)))
        self.assertNotIn(overdue,other.search(other._megatk_due_domain('overdue',self.day)))
