from datetime import timedelta
from io import BytesIO
from zipfile import ZipFile
from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user
from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestLegacyReportCompany20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a = cls.env.company
        cls.b = cls.env['res.company'].create({'name':'QA reports B'})
        cls.manager = new_test_user(cls.env,login='qa_old_reports_mgr',
            groups='base.group_user,reports.reportes_manager,base.group_allow_export,base.group_multi_company',
            company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])
        cls.no_export = new_test_user(cls.env,login='qa_old_reports_no_export',
            groups='base.group_user,reports.reportes_manager',
            company_id=cls.a.id,company_ids=[Command.set(cls.a.ids)])
        cls.now=fields.Datetime.now()
        cls.today=fields.Date.today()
        cls.stock = cls.env['stock.report.history']
        cls.loc_a = cls.env['stock.warehouse'].search([('company_id','=',cls.a.id)],limit=1).lot_stock_id
        cls.loc_b = cls.env['stock.warehouse'].with_company(cls.b).search([('company_id','=',cls.b.id)],limit=1).lot_stock_id
        cls.prod_a=cls.env['product.product'].create({
            'name':'=QA stock A','type':'consu','is_storable':True,'company_id':cls.a.id,'list_price':12})
        cls.prod_b=cls.env['product.product'].with_company(cls.b).create({
            'name':'QA stock B','type':'consu','is_storable':True,'company_id':cls.b.id,'list_price':14})

    def _report(self,company,location):
        return self.stock.with_company(company).create({'name':'QA stock',
            'date_from':self.now-timedelta(days=1),'date_to':self.now,
            'location_ids':[Command.set(location.ids)]})

    def test_stock_quant_totals_and_scope(self):
        quant=self.env['stock.quant']
        quant._update_available_quantity(self.prod_a,self.loc_a,10)
        quant.with_company(self.b)._update_available_quantity(self.prod_b,self.loc_b,21)
        own=self._report(self.a,self.loc_a)
        foreign=self._report(self.b,self.loc_b)
        own.generate_reports()
        foreign.generate_reports()
        self.assertEqual(own.report_differences.product_id,self.prod_a)
        self.assertEqual(own.report_differences.quantity_to,10)
        self.assertEqual(foreign.report_differences.product_id,self.prod_b)
        self.assertEqual(foreign.report_differences.quantity_to,21)
        report=self.stock.with_user(self.manager).with_context(allowed_company_ids=[self.a.id,self.b.id])
        self.assertEqual(report.search([('id','in',(own|foreign).ids)]).ids,own.ids)
        with self.assertRaises(AccessError):
            report.browse(foreign.id).read(['name'])
        line=self.env['stock.report.difference'].with_user(self.manager).with_context(allowed_company_ids=[self.a.id,self.b.id])
        with self.assertRaises(AccessError):
            line.browse(foreign.report_differences.id).read(['quantity_to'])
        switched=report.with_context(allowed_company_ids=[self.b.id,self.a.id])
        self.assertEqual(switched.search([('id','in',(own|foreign).ids)]).ids,foreign.ids)
        with self.assertRaises(AccessError),self.cr.savepoint():
            report.browse(own.id).write({'company_id':self.b.id})
        with self.assertRaises(AccessError):
            own.with_user(self.no_export).exportar_excel()
        action=own.exportar_excel()
        attachment=self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        self.assertEqual(attachment.res_id,own.id)
        self.assertEqual(attachment.res_model,own._name)
        self.assertFalse(attachment.public)
        with ZipFile(BytesIO(attachment.raw.content)) as z:
            self.assertIn(b'QA stock A',z.read('xl/sharedStrings.xml'))
            self.assertNotIn(b'QA stock B',z.read('xl/sharedStrings.xml'))
            self.assertNotIn(b'<f>',z.read('xl/worksheets/sheet1.xml'))
        wrong=self._report(self.a,self.loc_b)
        with self.assertRaises(ValidationError),self.cr.savepoint():
            wrong.generate_reports()

    def test_stock_completed_movement_with_equal_quantities(self):
        self.env['stock.quant']._update_available_quantity(self.prod_a,self.loc_a,10)
        customer=self.env.ref('stock.stock_location_customers')
        for origin,dest in ((self.loc_a,customer),(customer,self.loc_a)):
            move=self.env['stock.move'].create({'product_id':self.prod_a.id,
                'product_uom_qty':2,'uom_id':self.prod_a.uom_id.id,
                'location_id':origin.id,'location_dest_id':dest.id,'company_id':self.a.id})
            move._action_confirm()
            move.quantity=2
            move.picked=True
            move._action_done()
            self.assertEqual(move.state,'done')
        report=self._report(self.a,self.loc_a)
        report.date_to=fields.Datetime.now()
        report.generate_reports()
        self.assertEqual(report.report_lines_from.filtered(lambda r:r.product_id==self.prod_a).quantity,10)
        self.assertEqual(report.report_lines_to.filtered(lambda r:r.product_id==self.prod_a).quantity,10)
        self.assertFalse(report.report_differences.filtered(lambda r:r.product_id==self.prod_a))

    def test_support_scores_snapshot_and_double_confirmation(self):
        worker=new_test_user(self.env,login='qa_support_tech',groups='base.group_user',
            company_id=self.a.id,company_ids=[Command.set(self.a.ids)])
        assistant=new_test_user(self.env,login='qa_support_asst',groups='base.group_user',
            company_id=self.a.id,company_ids=[Command.set(self.a.ids)])
        brand=self.env['crm.lead.marca'].create({'name':'QA service brand','spt':True})
        service=self.env['crm.servicio'].create({'name':'QA service','marca_id':brand.id,
            'puntaje_taller':10,'puntaje_visita':8,'puntaje_llamada':6})
        stage=self.env['crm.stage'].create({'name':'QA closed','is_won':True})
        Lead=self.env['crm.lead'].with_context(tracking_disable=True,mail_create_nosubscribe=True)
        vals={'name':'QA ticket','company_id':self.a.id,'stage_id':stage.id,
            'date_deadline':self.today,'user_id':worker.id,'marca_spt':brand.id,
            'servicio_spt':service.id,'tipo_servicio':'taller'}
        first=Lead.create(dict(vals,tecnico_asistente_1=assistant.id))
        second=Lead.create(vals)
        score=self.env['sistema.puntaje.soporte'].create({'users_ids':[Command.set(worker.ids)],
            'stage_id':stage.id,'fecha_inicio':self.today,'fecha_final':self.today})
        score.generate_report()
        self.assertEqual(set(score.tickets_ids.ids),set((first|second).ids))
        self.assertEqual(sum(score.tabla_puntaje.mapped('total')),20)
        self.assertEqual(score.tabla_puntaje.filtered(lambda x:x.tecnico_id==worker).total,15)
        score.generate_report()
        self.assertEqual(len(score.tabla_detalle),3)
        self.assertFalse(first.puntuado)
        score.action_confirm()
        self.assertTrue(first.puntuado and second.puntuado)
        self.assertEqual(score.state,'hecho')
        self.assertFalse(first.fecha_movimiento or second.fecha_movimiento)
        action=score.exportar_excel()
        attachment=self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        self.assertEqual(attachment.res_id,score.id)
        self.assertFalse(attachment.public)
        with ZipFile(BytesIO(attachment.raw.content)) as z:
            self.assertIn(b'QA service',z.read('xl/sharedStrings.xml'))
            self.assertNotIn(b'<f>',z.read('xl/worksheets/sheet2.xml'))
        with self.assertRaises(ValidationError),self.cr.savepoint():
            score.action_confirm()
        with self.assertRaises(ValidationError),self.cr.savepoint():
            score.tabla_detalle[0].write({'taller_id':999})


@tagged('post_install','-at_install')
class TestCustomerPurchaseReportCompany20(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.other_data=cls.setup_other_company(name='QA legacy report other')
        cls.a=cls.company_data['company']
        cls.b=cls.other_data['company']
        cls.env.user.sudo().write({'company_ids':[Command.link(cls.b.id)]})
        for xmlid in ('sar.sar_fiscal_seq_user','fields_megatk.factura_credito_manager',
                      'precios_megatk.usuario_lista_precio_megatk','base.group_allow_export','reports.reportes_manager'):
            g=cls.env.ref(xmlid,raise_if_not_found=False)
            if g: cls.env.user.sudo().write({'group_ids':[Command.link(g.id)]})
        cls.partner=cls.env['res.partner'].create({'name':'QA shared report partner','company_id':False})
        cls.today=fields.Date.today()

    def _invoice(self,data,amount,post=True):
        company=data['company']
        self.partner.with_company(company).write({
            'property_account_receivable_id':data['default_account_receivable'].id,
            'property_account_payable_id':data['default_account_payable'].id})
        inv=self.env['account.move'].with_company(company).create({
            'company_id':company.id,'move_type':'out_invoice','partner_id':self.partner.id,
            'journal_id':data['default_journal_sale'].id,'invoice_date':self.today,
            'invoice_payment_term_id':self.pay_terms_a.id,
            'invoice_line_ids':[Command.create({'product_id':self.product_a.id,'name':'QA report line',
                'account_id':data['default_account_revenue'].id,'quantity':1,'price_unit':amount,
                'tax_ids':[Command.clear()]})]})
        if post: inv.action_post()
        return inv

    def test_company_totals_latest_invoice_empty_interval_and_export(self):
        first=self._invoice(self.company_data,100)
        last=self._invoice(self.company_data,200)
        foreign=self._invoice(self.other_data,999)
        self._invoice(self.company_data,444,post=False)
        report=self.env['customer.purchase.report'].with_company(self.a).create({
            'date_from':self.today,'date_to':self.today,
            'date_from_i2':self.today+timedelta(days=1),'date_to_i2':self.today+timedelta(days=2)})
        report.generate_reports()
        line=report.report_lines_from_customer_purchase.filtered(lambda r:r.partner_id==self.partner)
        self.assertEqual(line.purchase_amount,first.amount_total_signed+last.amount_total_signed)
        self.assertEqual(line.last_purchase,last)
        self.assertFalse(report.report_lines_to_customer_purchase)
        missing=report.report_differences_OI.filtered(lambda r:r.partner_id==self.partner)
        self.assertEqual(missing.amount_second,0)
        self.assertEqual(missing.amount_total,line.purchase_amount)
        report.volver_borrador()
        report.generate_reports()
        self.assertEqual(len(report.report_lines_from_customer_purchase.filtered(lambda r:r.partner_id==self.partner)),1)
        action=report.exportar_excel()
        attachment=self.env['ir.attachment'].browse(int(action['url'].split('/')[3].split('?')[0]))
        self.assertEqual(attachment.res_id,report.id)
        with ZipFile(BytesIO(attachment.raw.content)) as z:
            self.assertIn(b'QA shared report partner',z.read('xl/sharedStrings.xml'))
            self.assertNotIn(b'>999<',z.read('xl/worksheets/sheet1.xml'))
        alternative=report.exportar_excel_intervalo()
        attachment=self.env['ir.attachment'].browse(int(alternative['url'].split('/')[3].split('?')[0]))
        self.assertEqual(attachment.res_id,report.id)
        with ZipFile(BytesIO(attachment.raw.content)) as z:
            self.assertIn(b'QA shared report partner',z.read('xl/sharedStrings.xml'))
        # Direct injection of a foreign invoice into a locally owned report is denied.
        with self.assertRaises(AccessError),self.cr.savepoint():
            self.env['customer.purchase.report.line'].with_company(self.a).create({
                'report_purchase_customers':report.id,'partner_id':self.partner.id,
                'last_purchase':foreign.id,'purchase_amount':999})
