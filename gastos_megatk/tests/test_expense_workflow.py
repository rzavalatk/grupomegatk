from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestSyntheticStaffExpenses(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not (cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-')
                or cls.env.cr.dbname == 'staff_expense_synthetic_ci'):
            raise AssertionError('Expenses require isolated synthetic DB')
        cls.company=cls.env.company
        expense_roles=['gastos_megatk.grupo_gastos_personal_'+r for r in
                       ('manager','aprobar','rechazar','liquidar','desembolso')]
        roles=expense_roles+['gastos_megatk.grupo_gastos_tarjeta_manager',
                             'banks.banks_check_manager','banks.banks_debit_credit_manager']
        cls.env.user.sudo().write({'group_ids':[Command.link(cls.env.ref(x).id) for x in roles]})
        cls.manager=new_test_user(cls.env,login='synthetic_staff_expense_manager',
            groups='account.group_account_manager,'+','.join(roles),
            company_id=cls.company.id,company_ids=[Command.set(cls.company.ids)])
        cls.preparer=new_test_user(cls.env,login='synthetic_staff_expense_preparer',
            groups='account.group_account_manager,gastos_megatk.grupo_gastos_personal_manager',
            company_id=cls.company.id,company_ids=[Command.set(cls.company.ids)])
        cls.advance=cls.env['account.account'].create({
            'name':'Synthetic staff advance','code':'LABXADV','account_type':'asset_current',
            'company_ids':[Command.set(cls.company.ids)]})
        cls.bank=cls.env['account.account'].create({
            'name':'Synthetic staff expense bank','code':'LABXBANK','account_type':'asset_cash',
            'company_ids':[Command.set(cls.company.ids)]})
        cls.receivable=cls.env['account.account'].create({
            'name':'Synthetic staff return due','code':'LABXCXC','account_type':'asset_current',
            'company_ids':[Command.set(cls.company.ids)]})
        cls.expense=cls.company_data['default_account_expense']
        cls.journal=cls.env['account.journal'].create({
            'name':'Synthetic staff expense bank','code':'LXBNK','type':'bank',
            'company_id':cls.company.id,'default_account_id':cls.bank.id})
        cls.general=cls.env['account.journal'].create({
            'name':'Synthetic staff liquidation','code':'LXGEN','type':'general','company_id':cls.company.id})
        for kind,prefix in [('debit','LAB-XD-'),('transference','LAB-XT-')]:
            cls.env['ir.sequence'].create({'name':'Synthetic staff bank sequence '+kind,
                'prefix':prefix,'padding':4,'code':kind,'move_type':kind,
                'journal_id':cls.journal.id,'company_id':cls.company.id,
                'implementation':'no_gap','number_next':1})
        cls.partner=cls.env['res.partner'].create({
            'name':'Synthetic expense applicant','es_empleado':True,'account_id':cls.advance.id,
            'company_id':cls.company.id})
        cls.day=fields.Date.today()

    def _request(self):
        return self.env['gastos.megatk'].with_user(self.manager).create({
            'name':'Synthetic staff expense','company_id':self.company.id,
            'empleado_solicitud':self.partner.id,'tipo_gasto':'viatico',
            'fecha_inicio':self.day,'fecha_final':self.day,'cuenta_anticipo_id':self.advance.id,
            'detalle_gastos_ids':[Command.create({'name':'Synthetic item','monto':100})],
        })

    def _advance(self,request,kind='debit'):
        wizard=self.env['gastos.megatk.wizard.cheque'].with_user(self.manager).with_context(
            active_model='gastos.megatk',active_id=request.id).create({
            'company_id':self.company.id,'name':'Synthetic expense advance','fecha':self.day,
            'banco_id':self.journal.id,'monto':100,'doc_type':kind,
            'currency_id':self.company.currency_id.id,'currency_rate':1})
        wizard.generate_cheque()
        return wizard

    def _prepare(self,actual,kind='debit'):
        req=self._request()
        req.solicitar_aprobacion()
        req.aprobar_gastos()
        wizard=self._advance(req,kind)
        doc=req.banco_id or req.banco_debit_id
        self.assertEqual(doc.state,'validated')
        self.assertTrue(doc.move_id)
        self.assertAlmostEqual(req.monto_anticipo,100)
        wizard.generate_cheque()
        self.assertEqual(req.banco_id or req.banco_debit_id,doc)
        req.detalle_gastos_ids.monto_comprobante=actual
        req.write({'cuenta_gasto_id':self.expense.id,'cuenta_cxc_id':self.receivable.id,
                   'cuenta_caja_id':self.bank.id,'fecha_liquidacion':self.day,'journal_id':self.general.id})
        return req

    def _assert_liquidation(self,req,expected):
        req.liquidar_gastos()
        self.assertEqual(req.state,'liquidado')
        move=req.move_id
        self.assertEqual(move.state,'draft') # Existing accounting approval is separate.
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')),0)
        by_account={line.account_id.id:line.balance for line in move.line_ids}
        for account,amount in expected:
            self.assertAlmostEqual(by_account[account.id],amount)
        req.liquidar_gastos()
        self.assertEqual(req.move_id,move)
        return move

    def test_exact_advance_and_draft_cancellation(self):
        req=self._prepare(100)
        move=self._assert_liquidation(req,[(self.advance,-100),(self.expense,100)])
        req.cancelar_liquidados()
        self.assertEqual(req.state,'desembolso')
        self.assertFalse(req.move_id)
        self.assertFalse(move.exists())

    def test_less_than_advance_leaves_employee_receivable(self):
        req=self._prepare(80)
        self._assert_liquidation(req,[(self.advance,-100),(self.expense,80),(self.receivable,20)])

    def test_more_than_advance_leaves_cash_difference(self):
        req=self._prepare(120,kind='transference')
        self._assert_liquidation(req,[(self.advance,-100),(self.expense,120),(self.bank,-20)])

    def test_approval_roles_and_posted_entry_preserved(self):
        req=self._request()
        req.solicitar_aprobacion()
        with self.assertRaises(AccessError),self.cr.savepoint():
            req.with_user(self.preparer).aprobar_gastos()
        self.assertEqual(req.state,'pendiente')
        with self.assertRaises(ValidationError),self.cr.savepoint():
            req.write({'state':'aprobado'})
        req.aprobar_gastos()
        self._advance(req)
        req.detalle_gastos_ids.monto_comprobante=100
        req.write({'cuenta_gasto_id':self.expense.id,'fecha_liquidacion':self.day,'journal_id':self.general.id})
        move=self._assert_liquidation(req,[(self.advance,-100),(self.expense,100)])
        move.action_post()
        with self.assertRaises(UserError),self.cr.savepoint():
            req.cancelar_liquidados()
        self.assertEqual(move.state,'posted')
        self.assertEqual(req.move_id,move)

    def test_card_purchase_draft_entry_and_no_duplicate(self):
        card=self.env['gastos.tarjeta.megatk'].with_user(self.manager).create({
            'name':'Synthetic card purchase','company_id':self.company.id,
            'empleado_solicitud':self.partner.id,'fecha_inicio':self.day,
            'journal_id':self.journal.id,'currency_id':self.company.currency_id.id,'currency_rate':1,
            'detalle_gastos_ids':[Command.create({'account_id':self.expense.id,'name':'Synthetic card cost','monto':35})]})
        card.solicitar_aprobacion()
        self.assertAlmostEqual(card.total_gastos,35)
        card.liquidar_gastos()
        doc=card.debito_id
        self.assertEqual(card.state,'liquidado')
        self.assertEqual(doc.state,'validated')
        self.assertEqual(doc.move_id.state,'draft')
        self.assertAlmostEqual(sum(doc.move_id.line_ids.mapped('balance')),0)
        self.assertAlmostEqual(doc.move_id.line_ids.filtered(lambda l:l.account_id==self.bank).balance,-35)
        card.liquidar_gastos()
        self.assertEqual(card.debito_id,doc)
