from odoo import Command
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestLegacyFinance20(AccountTestInvoicingCommon):
    def test_historical_finance_isolation_and_guards(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        a=self.env.company
        b=self.env['res.company'].create({'name':'QA finance other company'})
        reader=new_test_user(self.env, login='qa_legacy_finance_reader', groups='base.group_user,base.group_multi_company,prestamos.prestamo_manager,account.group_account_readonly',company_id=a.id,company_ids=[Command.set([a.id,b.id])])
        ordinary=new_test_user(self.env,login='qa_legacy_finance_ordinary',groups='base.group_user')
        partner=self.env['res.partner'].create({'name':'QA historical affiliate','company_id':a.id})
        account=self.company_data['default_account_revenue']
        journal=self.company_data['default_journal_bank']
        product=self.env['product.product'].create({'name':'QA finance service','type':'service','company_id':a.id})
        # Synthetic rows only; no live loans or accounting moves.
        self.env.cr.execute("""INSERT INTO prestamos (name,company_id,res_partner_id,currency_id,fecha_inicio,meses_cred,payment_term_id,recibir_pagos,producto_gasto_id,producto_interes_id,account_id,account_redes_id,tipo_prestamo,state,monto_cxc,monto_finan,monto_restante) VALUES ('QA historical operation',%s,%s,%s,now(),12,%s,%s,%s,%s,%s,%s,'personal','proceso',1000,1000,750) RETURNING id""",(a.id,partner.id,a.currency_id.id,self.pay_terms_a.id,journal.id,product.id,product.id,account.id,account.id))
        loan=self.env.cr.fetchone()[0]
        quotas=[]
        for company in (a,b):
            self.env.cr.execute("INSERT INTO prestamos_cuotas (name,company_id,cuotas_prestamo_id,cuota_capital,pago,saldo,state) VALUES ('QA installment',%s,%s,250,250,750,'hecho') RETURNING id",(company.id,loan));quotas.append(self.env.cr.fetchone()[0])
        affiliates=[]
        for company in (a,b):
            self.env.cr.execute("INSERT INTO prestamos_afiliados (name_mostrar,res_partner_prov_id,company_id,fecha_apertura,pagos_id,active,saldo_inicial,state) VALUES ('QA affiliate',%s,%s,current_date,%s,true,500,'validado') RETURNING id",(partner.id,company.id,account.id));affiliates.append(self.env.cr.fetchone()[0])
        movements=[]
        for affiliate in affiliates:
            self.env.cr.execute("INSERT INTO prestamos_afiliados_movimientos (moviminetos_id,date,name,debe,haber) VALUES (%s,current_date,'QA movement',500,50) RETURNING id",(affiliate,));movements.append(self.env.cr.fetchone()[0])
        ctx={'allowed_company_ids':[a.id,b.id]}
        def model(name): return self.env[name].with_user(reader).with_context(**ctx)
        op=model('prestamos').browse(loan)
        self.assertEqual((op.monto_cxc,op.monto_finan,op.monto_restante),(1000,1000,750))
        self.assertEqual(model('prestamos.cuotas').search([('id','in',quotas)]).ids,quotas[:1])
        self.assertEqual(model('prestamos.afiliados').search([('id','in',affiliates)]).ids,affiliates[:1])
        self.assertEqual(model('prestamos.afiliados.movimientos').search([('id','in',movements)]).ids,movements[:1])
        self.assertEqual(model('prestamos.afiliados').with_company(b).search([('id','in',affiliates)]).ids,affiliates[1:])
        with self.assertRaises(AccessError): self.env['prestamos'].with_user(ordinary).browse(loan).read(['monto_cxc'])
        with self.assertRaises(AccessError): model('prestamos.cuotas').browse(quotas[1]).read(['saldo'])
        before=self.env['account.move'].search_count([])
        for action in (op.validar,op.crear_factura,op.cancelar,op.unlink,lambda:op.write({'monto_restante':0}),lambda:self.env['prestamos.cuota.wizard.cheque'].ingresar_pago(250)):
            with self.assertRaises(UserError): action()
        with self.assertRaises(UserError): model('prestamos.afiliados').browse(affiliates[0]).read(['saldo_real'])
        self.assertEqual(self.env['account.move'].search_count([]),before)
        self.assertEqual(op.monto_restante,750)
        self.assertEqual(self.env['prestamos.cuotas'].sudo().browse(quotas[1]).saldo,750)
