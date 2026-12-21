"""Single contractual due date; fixtures are synthetic and never production loans."""
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestSingleMaturityLoan(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'FICTITIOUS single-maturity borrower'})
        cls.currency = cls.env.ref('base.HNL')
        cls.currency.active = True

    def _loan(self, **extra):
        vals = {
            'partner_id': self.partner.id, 'operation_type': 'loan',
            'currency_id': self.currency.id, 'principal_amount': 250000,
            'interest_rate': 4, 'rate_period': 'monthly', 'term_months': 12,
            'calculation_method': 'single_maturity', 'date': '2026-12-22',
            # A former monthly first date must never create an early due installment.
            'first_payment_date': '2027-01-22', 'late_fee_method': 'balance_monthly',
            'late_fee_rate': 2, 'grace_days': 5,
        }
        vals.update(extra)
        op = self.env['lenka.financial.operation'].create(vals)
        op.action_generate_schedule()
        return op

    def _active_past_loan(self, **extra):
        op = self._loan(date='2024-12-22', first_payment_date='2025-01-22', **extra)
        # Test-fixture state only; no real contract, funds or bank transaction.
        op.state = 'active'
        return op

    def _pay(self, op, amount=370000, date=None):
        payment = self.env['lenka.payment'].create({
            'operation_id': op.id, 'amount': amount,
            'payment_date': date or op.single_maturity_date, 'payment_method': 'transfer',
        })
        payment.action_post()
        return payment

    def _statement(self, op, date_from, date_to):
        statement = self.env['lenka.statement'].create({
            'statement_type': 'operation', 'partner_id': self.partner.id,
            'operation_id': op.id, 'company_id': op.company_id.id,
            'currency_id': op.currency_id.id, 'date_from': date_from, 'date_to': date_to,
        })
        statement.action_generate()
        return statement

    def test_reference_one_installment_simple_interest_and_exact_maturity(self):
        moves = self.env['account.move'].search_count([])
        op = self._loan()
        line = op.schedule_line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.sequence, 1)
        self.assertEqual(line.date, fields.Date.to_date('2027-12-22'))
        self.assertEqual(op.single_maturity_date, line.date)
        self.assertEqual(line.opening_balance, 250000)
        self.assertEqual(line.capital, 250000)
        self.assertEqual(line.interest, 120000)
        self.assertEqual(line.payment, 370000)
        self.assertEqual(line.closing_balance, 0)
        self.assertEqual(op.single_maturity_interest, 120000)
        self.assertEqual(op.single_maturity_total, 370000)
        self.assertEqual(self.env['account.move'].search_count([]), moves)
        self.assertFalse(op.disbursement_ids)

    def test_different_amount_rate_term_and_annual_rate(self):
        for vals, interest, total in [
                ({'principal_amount': 98000, 'interest_rate': 2.25, 'term_months': 6}, 13230, 111230),
                ({'interest_rate': 48, 'rate_period': 'annual'}, 120000, 370000),
                ({'interest_rate': 0}, 0, 250000),
                ({'term_months': 1}, 10000, 260000)]:
            with self.subTest(vals=vals):
                op = self._loan(**vals)
                self.assertEqual(len(op.schedule_line_ids), 1)
                self.assertEqual(op.schedule_line_ids.interest, interest)
                self.assertEqual(op.schedule_line_ids.payment, total)

    def test_financed_amount_and_final_rounding_are_used(self):
        op = self._loan(down_payment=50000, interest_rate=1.255, term_months=7)
        self.assertEqual(op.financed_amount, 200000)
        self.assertEqual(op.schedule_line_ids.capital, 200000)
        self.assertEqual(op.schedule_line_ids.interest, 17570)
        self.assertEqual(op.schedule_line_ids.payment, 217570)

    def test_month_end_and_leap_date_follow_calendar_months(self):
        for start, months, due in [('2028-02-29', 12, '2029-02-28'),
                                    ('2027-01-31', 1, '2027-02-28')]:
            with self.subTest(start=start):
                op = self._loan(date=start, term_months=months)
                self.assertEqual(op.schedule_line_ids.date, fields.Date.to_date(due))
                self.assertEqual(op.schedule_line_ids.interest, 10000 * months)

    def test_interest_only_and_level_methods_keep_their_monthly_installments(self):
        for method in ('interest_only', 'level'):
            op = self._loan(calculation_method=method)
            self.assertEqual(len(op.schedule_line_ids), 12)
            self.assertEqual(op.schedule_line_ids.sorted('sequence')[0].date, fields.Date.to_date('2027-01-22'))
            self.assertFalse(op.single_maturity_date)
            self.assertEqual(op.single_maturity_interest, 0)

    def test_nonloan_and_incompatible_first_period_proration_rejected(self):
        for vals in ({'operation_type': 'financing'}, {'operation_type': 'lease'},
                     {'prorate_first_interest': True}):
            with self.subTest(vals=vals), self.assertRaises(ValidationError), self.cr.savepoint():
                self._loan(**vals)

    def test_form_exposes_one_due_date_and_simple_interest_preview(self):
        op = self._loan()
        with Form(op) as form:
            self.assertEqual(fields.Date.to_date(form.single_maturity_date), fields.Date.to_date('2027-12-22'))
            self.assertEqual(form.single_maturity_interest, 120000)
            self.assertEqual(form.single_maturity_total, 370000)

    def test_editable_term_change_requires_fresh_schedule(self):
        op = self._loan()
        original = op.schedule_line_ids
        op.term_months = 6
        self.assertFalse(op.schedule_line_ids)
        self.assertFalse(original.exists())
        op.action_generate_schedule()
        self.assertEqual(op.schedule_line_ids.date, fields.Date.to_date('2027-06-22'))
        self.assertEqual(op.schedule_line_ids.interest, 60000)
        op.calculation_method = 'level'
        self.assertFalse(op.schedule_line_ids)
        op.action_generate_schedule()
        self.assertEqual(len(op.schedule_line_ids), 6)

    def test_approved_terms_and_generation_are_locked(self):
        op = self._loan(is_quote=False)
        guarantor = self.env['res.partner'].create({'name': 'FICTITIOUS maturity guarantor'})
        op.guarantor_ids = [(6, 0, guarantor.ids)]
        op.action_approve()
        before = op.schedule_line_ids.read(['date', 'capital', 'interest', 'payment'])
        for vals in ({'date': '2026-12-23'}, {'term_months': 6}, {'calculation_method': 'level'}):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                op.write(vals)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            op.action_generate_schedule()
        self.assertEqual(before, op.schedule_line_ids.read(['date', 'capital', 'interest', 'payment']))

    def test_no_mora_before_or_on_due_date_and_through_grace(self):
        op = self._loan()
        for date in ('2027-01-22', '2027-06-22', '2027-12-21', '2027-12-22', '2027-12-27'):
            op._update_balance_late_fees(fields.Date.to_date(date))
            self.assertEqual(op.schedule_line_ids.late_fee_due, 0)
        op._update_balance_late_fees(fields.Date.to_date('2027-12-28'))
        self.assertAlmostEqual(op.schedule_line_ids.late_fee_due, 166.67, places=2)
        # Replay is deterministic and does not capitalize the L120,000 interest.
        op._update_balance_late_fees(fields.Date.to_date('2027-12-28'))
        self.assertAlmostEqual(op.schedule_line_ids.late_fee_due, 166.67, places=2)

    def test_legacy_mora_method_also_waits_for_final_due_date(self):
        op = self._active_past_loan(late_fee_method='legacy')
        with patch.object(fields.Date, 'context_today', return_value=fields.Date.to_date('2025-06-22')):
            op.action_update_late_fees()
        self.assertEqual(op.schedule_line_ids.late_fee_due, 0)

    def test_collection_at_maturity_separates_interest_and_capital_once(self):
        op = self._active_past_loan()
        payment = self._pay(op)
        self.assertEqual(payment.interest_amount, 120000)
        self.assertEqual(payment.capital_amount, 250000)
        self.assertEqual(payment.late_fee_amount, 0)
        self.assertEqual(payment.unapplied_amount, 0)
        self.assertEqual(op.schedule_line_ids.payment_state, 'paid')
        self.assertEqual(op.outstanding_capital, 0)
        allocations = payment.allocation_line_ids
        payment.action_post()
        self.assertEqual(payment.allocation_line_ids, allocations)
        self.assertEqual(op.paid_interest, 120000)
        self.assertEqual(op.paid_capital, 250000)

    def test_partial_collections_at_maturity_and_cancellation_restore_balances(self):
        op = self._active_past_loan()
        first = self._pay(op, 100000)
        self.assertEqual(first.interest_amount, 100000)
        self.assertEqual(first.capital_amount, 0)
        final = self._pay(op, 270000)
        self.assertEqual(final.interest_amount, 20000)
        self.assertEqual(final.capital_amount, 250000)
        self.assertEqual(op.outstanding_capital, 0)
        final.action_cancel()
        self.assertEqual(op.outstanding_capital, 250000)
        self.assertEqual(op.paid_interest, 100000)
        first.action_cancel()
        self.assertEqual(op.paid_interest, 0)
        self.assertEqual(op.schedule_line_ids.interest, 120000)

    def test_undefined_early_settlement_does_not_waive_future_interest(self):
        op = self._active_past_loan()
        with self.assertRaisesRegex(ValidationError, 'anticipada'), self.cr.savepoint():
            self._pay(op, 250000, date='2025-06-22')
        with patch.object(fields.Date, 'context_today', return_value=fields.Date.to_date('2025-06-22')):
            with self.assertRaisesRegex(ValidationError, 'anticipada'):
                op.get_payoff_amount()
        self.assertEqual(op.paid_capital, 0)
        self.assertEqual(op.paid_interest, 0)

    def test_bank_draft_books_principal_and_interest_in_separate_accounts(self):
        op = self._active_past_loan()
        company = op.company_id
        specs = [('SMC1', 'Capital', 'asset_receivable'), ('SMC2', 'Interest', 'income'),
                 ('SMC3', 'Mora', 'income'), ('SMC4', 'Bank', 'asset_cash')]
        accounts = self.env['account.account'].create([
            {'code': code, 'name': 'FICTITIOUS maturity ' + name,
             'account_type': kind, 'company_ids': [(6, 0, company.ids)],
             'reconcile': kind == 'asset_receivable'} for code, name, kind in specs])
        journal = self.env['account.journal'].create({
            'name': 'FICTITIOUS maturity bank', 'code': 'SMBK', 'type': 'bank',
            'company_id': company.id, 'currency_id': self.currency.id,
            'default_account_id': accounts[3].id})
        company.write({'lenka_portfolio_account_id': accounts[0].id,
                       'lenka_interest_income_account_id': accounts[1].id,
                       'lenka_late_fee_income_account_id': accounts[2].id})
        payment = self.env['lenka.payment'].create({
            'operation_id': op.id, 'payment_date': op.single_maturity_date, 'amount': 370000,
            'payment_method': 'transfer', 'collection_destination': 'bank',
            'collection_journal_id': journal.id})
        payment.action_apply_and_prepare_collection()
        move = payment.move_id
        self.assertEqual(move.state, 'draft')
        self.assertEqual(move.journal_id, journal)
        for account, expected in ((accounts[3], 370000), (accounts[0], -250000), (accounts[1], -120000)):
            self.assertEqual(sum(move.line_ids.filtered(lambda l: l.account_id == account).mapped('amount_currency')), expected)
        self.assertAlmostEqual(sum(move.line_ids.mapped('balance')), 0, places=2)
        payment.action_prepare_collection()
        self.assertEqual(payment.move_id, move)

    def test_contract_and_quote_show_single_payment_and_no_capitalization(self):
        op = self._loan(security_mode='sole_signature')
        template = self.env['lenka.contract.template']._approved_unsecured_loan_template(op.company_id)
        body = op._render_lenka_template(template)
        self.assertIn('2027-12-22', body)
        self.assertIn('370,000.00', body)
        self.assertIn('120,000.00', body)
        self.assertIn('sin capitalizacion de intereses', body)
        self.assertIn('No hay cuotas mensuales exigibles', body)
        self.assertNotIn('2027-01-22', body)
        html, _ = self.env['ir.actions.report']._render_qweb_html(
            'lenka_financiero.action_report_lenka_quote', op.ids)
        self.assertIn(b'370,000.00', html)
        self.assertIn(b'Un solo pago', html)

    def test_statement_before_maturity_is_not_a_monthly_interest_charge(self):
        op = self._active_past_loan()
        statement = self._statement(op, '2025-06-01', '2025-06-30')
        self.assertFalse(statement.line_ids)
        self.assertEqual(statement.period_interest, 0)
        self.assertEqual(statement.period_late_fees, 0)
        self.assertEqual(statement.closing_balance, 250000)
        self.assertEqual(statement.single_maturity_interest, 120000)
        self.assertEqual(statement.single_maturity_total, 370000)
        html, _ = self.env['ir.actions.report']._render_qweb_html(
            'lenka_financiero.action_report_lenka_statement', statement.ids)
        self.assertIn(b'condiciones originales del contrato', html)
        self.assertIn(b'370,000.00', html)
        self.assertIn(b'capital pendiente al corte', html)

    def test_statement_at_collection_separates_components_and_closes_capital(self):
        op = self._active_past_loan()
        payment = self._pay(op)
        statement = self._statement(op, '2025-12-01', '2025-12-31')
        self.assertEqual(statement.opening_balance, 250000)
        self.assertEqual(statement.period_capital, 250000)
        self.assertEqual(statement.period_interest, 120000)
        self.assertEqual(statement.period_late_fees, 0)
        self.assertEqual(statement.closing_balance, 0)
        self.assertEqual(len(statement.line_ids), 1)
        self.assertEqual(statement.line_ids.credit, payment.amount)
