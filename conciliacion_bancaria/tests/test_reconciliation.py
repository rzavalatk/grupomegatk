from datetime import timedelta
from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticBankStatement(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not (cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-')
                or cls.env.cr.dbname == 'bank_statement_synthetic_ci'):
            raise AssertionError('Bank statement tests require isolated synthetic database')
        cls.company = cls.env.company
        roles = ['conciliacion_bancaria.conciliacion_bancaria_manager',
                 'conciliacion_bancaria.conciliacion_bancaria_line_manager']
        cls.env.user.sudo().write({'group_ids': [Command.link(cls.env.ref(x).id) for x in roles]})
        cls.manager = new_test_user(cls.env, login='synthetic_statement_manager',
            groups='account.group_account_manager,' + ','.join(roles),
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.reader = new_test_user(cls.env, login='synthetic_statement_reader',
            groups='account.group_account_readonly,conciliacion_bancaria.conciliacion_bancaria_user,conciliacion_bancaria.conciliacion_bancaria_line_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.bank = cls.env['account.account'].create({
            'name': 'Synthetic statement bank', 'code': 'LABRECON01',
            'account_type': 'asset_cash', 'company_ids': [Command.set(cls.company.ids)]})
        cls.journal = cls.env['account.journal'].create({
            'name': 'Synthetic statement journal', 'code': 'LRC01', 'type': 'bank',
            'company_id': cls.company.id, 'default_account_id': cls.bank.id})
        cls.counterpart = cls.company_data['default_account_revenue']
        cls.day = fields.Date.today()

    def _entry(self, amount, date=None, journal=None, bank=None, currency=None, rate=1):
        journal = journal or self.journal
        bank = bank or self.bank
        currency = currency or self.company.currency_id
        base = amount * rate
        entry = self.env['account.move'].with_user(self.manager).create({
            'move_type': 'entry', 'company_id': self.company.id, 'journal_id': journal.id,
            'date': date or self.day, 'ref': 'Synthetic bank statement item',
            'line_ids': [Command.create({'name': 'Synthetic bank adjustment', 'account_id': bank.id,
                'debit': max(base, 0), 'credit': max(-base, 0),
                'currency_id': currency.id, 'amount_currency': amount}),
                Command.create({'name': 'Synthetic counterpart', 'account_id': self.counterpart.id,
                'debit': max(-base, 0), 'credit': max(base, 0),
                'currency_id': currency.id, 'amount_currency': -amount})],
        })
        entry.action_post()
        return entry.line_ids.filtered(lambda l: l.account_id == bank)

    def _statement(self, opening=100, closing=125, date=None, bank=None, currency=None):
        bank = bank or self.bank
        return self.env['conicliacion.bancaria'].with_user(self.manager).create({
            'company_id': self.company.id, 'account_id': bank.id,
            'currency_id': (currency or self.company.currency_id).id,
            'date': date or self.day, 'name': 'Synthetic bank statement',
            'saldo_inicial': opening, 'saldo_final': closing,
        })

    def test_mark_unmark_only_custom_statement_flags(self):
        plus = self._entry(40)
        minus = self._entry(-15)
        initial_native = (plus.reconciled, minus.reconciled)
        statement = self._statement()
        statement.get_movimientos()
        statement.get_movimientos()
        self.assertEqual(len(statement.conciliacion_line), 2)
        statement.conciliacion_line.write({'es_conciliado': True})
        self.assertAlmostEqual(statement.difference, 0)
        statement.action_validate()
        self.assertEqual(statement.state, 'validated')
        self.assertEqual((plus | minus).bank_statement_conciliation_id, statement)
        self.assertTrue(all((plus | minus).mapped('es_conciliado')))
        self.assertEqual((plus.reconciled, minus.reconciled), initial_native)
        statement.action_validate()
        statement.action_anulated()
        self.assertEqual(statement.state, 'anulated')
        self.assertFalse((plus | minus).bank_statement_conciliation_id)
        self.assertFalse(any((plus | minus).mapped('es_conciliado')))
        self.assertEqual((plus.reconciled, minus.reconciled), initial_native)
        self.assertEqual(plus.move_id.state, 'posted')
        self.assertEqual(minus.move_id.state, 'posted')

    def test_duplicate_and_incorrect_balance_rejected(self):
        line = self._entry(25)
        one, two = self._statement(), self._statement()
        for statement in (one, two):
            statement.get_movimientos()
            statement.conciliacion_line.es_conciliado = True
        one.saldo_final = 126
        with self.assertRaises(UserError), self.cr.savepoint():
            one.action_validate()
        self.assertFalse(line.es_conciliado)
        one.saldo_final = 125
        one.action_validate()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            two.action_validate()
        self.assertEqual(line.bank_statement_conciliation_id, one)
        self.assertEqual(two.state, 'draft')
        with self.assertRaises(UserError), self.cr.savepoint():
            one.conciliacion_line.write({'es_conciliado': False})

    def test_reader_cannot_validate_or_change_state(self):
        self._entry(25)
        statement = self._statement()
        statement.get_movimientos()
        statement.conciliacion_line.es_conciliado = True
        restricted = statement.with_user(self.reader)
        self.assertEqual(restricted.read(['saldo_final'])[0]['saldo_final'], 125)
        with self.assertRaises(AccessError), self.cr.savepoint():
            restricted.action_validate()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            statement.write({'state': 'validated'})
        self.assertEqual(statement.state, 'draft')

    def test_prior_balance_respects_cutoff(self):
        earlier = self.day - timedelta(days=2)
        self._entry(25, date=earlier)
        first = self._statement(date=earlier)
        first.get_movimientos()
        first.conciliacion_line.es_conciliado = True
        first.action_validate()
        self._entry(5, date=self.day)
        second = self._statement(opening=0, closing=130)
        second.get_movimientos()
        self.assertEqual(second.saldo_inicial, 125)
        self.assertEqual(len(second.conciliacion_line), 1)
        self.assertEqual(second.conciliacion_line.debe, 5)
        second.conciliacion_line.es_conciliado = True
        second.action_validate()

    def _wizard(self, statement, kind, detail_kind):
        return self.env['conciliacion.wizard.movimientos'].with_user(self.manager).with_context(
            active_model='conicliacion.bancaria', active_id=statement.id).create({
            'company_id': self.company.id, 'account_id': self.bank.id,
            'journal_id': self.journal.id, 'doc_type': kind, 'name': 'Synthetic manual movement',
            'monto': 15, 'fecha': self.day, 'currency_id': self.company.currency_id.id, 'currency_rate': 1,
            'wizard_ids': [Command.create({'account_id': self.counterpart.id,
                'amount': 15, 'move_type': detail_kind})]})

    def test_wizard_debit_credit_and_replay(self):
        statement = self._statement()
        for kind, expected in [('debit', -15), ('credit', 15)]:
            wizard = self._wizard(statement, kind, kind)
            self.assertAlmostEqual(wizard.rest_credit, 0)
            wizard.generate_asiento()
            move = wizard.move_id
            self.assertEqual(move.state, 'posted')
            bank_line = move.line_ids.filtered(lambda l: l.account_id == self.bank)
            self.assertAlmostEqual(bank_line.balance, expected)
            self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0)
            wizard.generate_asiento()
            self.assertEqual(wizard.move_id, move)
        self.assertEqual(len(statement.conciliacion_line), 2)
        self.assertFalse(any(statement.conciliacion_line.mapped('es_conciliado')))

    def test_foreign_currency_statement_uses_signed_currency_amount(self):
        currency = self.env['res.currency'].with_context(active_test=False).search([
            ('id', '!=', self.company.currency_id.id), ('name', 'in', ['USD', 'EUR'])], limit=1)
        currency.active = True
        self.env['res.currency.rate'].create({
            'currency_id': currency.id, 'company_id': self.company.id, 'name': self.day, 'rate': 0.5})
        bank = self.env['account.account'].create({'name': 'Synthetic FX statement account',
            'code': 'LABRECONFX', 'currency_id': currency.id, 'account_type': 'asset_cash',
            'company_ids': [Command.set(self.company.ids)]})
        journal = self.env['account.journal'].create({'name': 'Synthetic FX statement journal',
            'code': 'LRCFX', 'type': 'bank', 'company_id': self.company.id,
            'default_account_id': bank.id, 'currency_id': currency.id})
        line = self._entry(25, bank=bank, journal=journal, currency=currency, rate=2)
        statement = self._statement(bank=bank, currency=currency)
        statement.get_movimientos()
        self.assertEqual(statement.conciliacion_line.move_line_id, line)
        self.assertAlmostEqual(statement.conciliacion_line.debe, 50)
        self.assertAlmostEqual(statement.conciliacion_line.importe_moneda, 25)
        statement.conciliacion_line.es_conciliado = True
        self.assertAlmostEqual(statement.difference, 0)
        statement.action_validate()

    def test_reports_have_selected_and_unselected_lines(self):
        plus = self._entry(25)
        minus = self._entry(-5)
        statement = self._statement()
        statement.get_movimientos()
        statement.conciliacion_line.filtered(lambda detail: detail.move_line_id == plus).es_conciliado = True
        reports = self.env['ir.actions.report']
        selected = reports._render_qweb_html('conciliacion_bancaria.conciliacion_print', statement.ids)[0]
        pending = reports._render_qweb_html('conciliacion_bancaria.unconciliacion_print', statement.ids)[0]
        self.assertIn(plus.move_id.name.encode(), selected)
        self.assertNotIn(minus.move_id.name.encode(), selected)
        self.assertIn(minus.move_id.name.encode(), pending)
        self.assertNotIn(plus.move_id.name.encode(), pending)
