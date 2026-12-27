from datetime import timedelta
from io import BytesIO
from zipfile import ZipFile
from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestSyntheticCommissions(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not (cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-')
                or cls.env.cr.dbname=='commission_synthetic_ci'):
            raise AssertionError('Commissions require isolated synthetic database')
        cls.company=cls.env.company
        roles=['hr.group_hr_user','precios_megatk.manager_lista_precio_megatk']
        for xmlid in ('sar.sar_fiscal_seq_user','fields_megatk.factura_credito_manager'):
            if cls.env.ref(xmlid,raise_if_not_found=False):
                roles.append(xmlid)
        cls.env.user.sudo().write({'group_ids':[Command.link(cls.env.ref(x).id) for x in roles]})
        if 'region' in cls.env['account.payment']._fields:
            cls.env.user.sudo().write({'ubicacion_vendedor':'3'})
        cls.operator=new_test_user(cls.env,login='synthetic_commission_operator',
            groups='account.group_account_manager,hr.group_hr_user,precios_megatk.usuario_lista_precio_megatk',
            company_id=cls.company.id,company_ids=[Command.set(cls.company.ids)])
        cls.seller=new_test_user(cls.env,login='synthetic_commission_seller',
            groups='base.group_user,sales_team.group_sale_salesman',
            company_id=cls.company.id,company_ids=[Command.set(cls.company.ids)])
        cls.seller.sudo().write({'tipo_vendedor':'1'})
        cls.outsider=new_test_user(cls.env,login='synthetic_commission_outsider',
            groups='account.group_account_manager',company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)])
        cls.partner=cls.env['res.partner'].create({'name':'Synthetic commission buyer'})
        cls.product=cls.env['product.product'].create({'name':'Synthetic commission item',
            'list_price':100,'x_comisiones_a':5,'x_comisiones_m':4})
        kind=cls.env['lista.precios.tipo.descuento'].create({'name':'Synthetic price A','tipo_precio':'a'})
        cls.price=cls.env['lista.precios.producto'].create({'name':kind.id,'product_id':cls.product.product_tmpl_id.id,
            'precio':100,'descuento':0})
        cls.day=fields.Date.today()
        cls.outstanding=cls.env['account.account'].create({'name':'Synthetic commission outstanding',
            'code':'LABCOMM01','account_type':'asset_current','reconcile':True,
            'company_ids':[Command.set(cls.company.ids)]})

    def _invoice(self,age=5,partial=True):
        due=self.day-timedelta(days=age)
        invoice=self.env['account.move'].create({
            'move_type':'out_invoice','partner_id':self.partner.id,'company_id':self.company.id,
            'journal_id':self.company_data['default_journal_sale'].id,'invoice_date':due-timedelta(days=5),
            'invoice_date_due':due,'invoice_payment_term_id':False,'invoice_user_id':self.seller.id,
            'invoice_line_ids':[Command.create({'product_id':self.product.id,'name':'Synthetic commission item',
                'quantity':1,'price_unit':100,'account_id':self.company_data['default_account_revenue'].id,
                'tax_ids':[Command.clear()],'precio_id':self.price.id,'x_user_id':self.seller.id})],
        })
        invoice.action_post()
        if partial:
            journal=self.company_data['default_journal_bank']
            payment=self.env['account.payment'].create({'partner_id':self.partner.id,
                'partner_type':'customer','payment_type':'inbound','amount':40,'date':self.day,
                'journal_id':journal.id,'payment_method_line_id':journal.inbound_payment_method_line_ids[:1].id,
                'outstanding_account_id':self.outstanding.id})
            payment.action_post()
            lines=(invoice.line_ids|payment.move_id.line_ids).filtered(lambda l:l.account_id.account_type=='asset_receivable')
            lines.reconcile()
            self.assertEqual(invoice.payment_state,'partial')
            self.assertEqual(invoice.reconciled_payment_ids,payment)
        self.assertEqual(invoice.invoice_date_due,due)
        return invoice

    def _batch(self):
        return self.env['account.comisiones'].with_user(self.operator).create({
            'company_id':self.company.id,'date':self.day,'type':'Vantas',
            'users_ids':[Command.set(self.seller.ids)]})

    def test_legacy_age_bands_and_early_payment(self):
        model=self.env['account.comisiones.line']
        for age,pct in [(0,100),(14,100),(15,50),(44,50),(45,10),(74,10),(75,0),(100,0)]:
            candidate=model.new({'antiguedad_pago':age,'forma_comision':100})
            self.assertEqual(candidate.pocentaje_pago,pct)
            self.assertAlmostEqual(candidate.comision_pagar,pct)
        self.assertEqual(self.env['account.comisiones'].rangeDate(self.day,self.day-timedelta(days=2)),0)

    def test_partial_invoice_calculation_duplicate_marker_and_excel(self):
        invoice=self._invoice()
        self._invoice(partial=False)
        batch=self._batch()
        batch.init_comisiones()
        self.assertEqual(batch.facturas_ids,invoice)
        self.assertEqual(len(batch.comision_line),1)
        duplicate=self._batch()
        with self.assertRaises(UserError),self.cr.savepoint():
            duplicate.init_comisiones()
        batch.proccess_comisiones()
        line=batch.comision_line
        self.assertEqual(line.antiguedad_pago,5)
        self.assertAlmostEqual(line.pocentaje_comision,5)
        self.assertAlmostEqual(line.posible_comision,5)
        self.assertAlmostEqual(line.comision_pagar,5)
        self.assertAlmostEqual(invoice.amount_residual,60)
        self.assertEqual(line.currency_id,invoice.currency_id)
        action=batch.gen_excel()
        self.assertEqual(action['type'],'ir.actions.act_url')
        attachment=self.env['ir.attachment'].search([('res_model','=',batch._name),('res_id','=',batch.id)],limit=1)
        self.assertTrue(attachment)
        self.assertFalse(attachment.public)
        with ZipFile(BytesIO(attachment.raw.content)) as workbook:
            strings=workbook.read('xl/sharedStrings.xml').decode()
            self.assertIn('Synthetic commission buyer',strings)
            self.assertIn('Moneda',strings)
        with self.assertRaises(AccessError),self.cr.savepoint():
            attachment.with_user(self.outsider).read(['raw'])
        batch.depurar_facturas()
        self.assertEqual(invoice.x_comision,'1')
        self.assertEqual(batch.state,'done')
        with self.assertRaises(UserError),self.cr.savepoint():
            batch.cancel()
        batch.quit_depurar_facturas()
        self.assertEqual(invoice.x_comision,'2')

    def test_store_percentage_preserves_legacy_two_point_five_adjustment(self):
        invoice=self._invoice()
        self.seller.sudo().write({'tipo_vendedor':'2'})
        batch=self._batch()
        batch.init_comisiones()
        batch.proccess_comisiones()
        self.assertAlmostEqual(batch.comision_line.pocentaje_comision,2)
        self.assertAlmostEqual(batch.comision_line.comision_pagar,2)

    def test_outside_legacy_policy_not_marked_paid(self):
        invoice=self._invoice(age=101)
        batch=self._batch()
        batch.init_comisiones()
        with self.assertRaises(ValidationError),self.cr.savepoint():
            batch.proccess_comisiones()
        self.assertEqual(batch.state,'init')
        self.assertEqual(invoice.x_comision,'2')
        with self.assertRaises(AccessError),self.cr.savepoint():
            batch.with_user(self.outsider).read(['name'])
