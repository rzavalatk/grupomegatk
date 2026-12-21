"""Synthetic quotes only: optional Actual/30 first interest, unchanged amortization."""
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import Form
from odoo.tests.common import TransactionCase


class TestFirstLoanInterest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'FICTITIOUS first-period borrower'})
        cls.currency = cls.env.ref('base.HNL')
        cls.currency.active = True

    def _quote(self, **extra):
        vals = {
            'partner_id': self.partner.id, 'operation_type': 'loan',
            'currency_id': self.currency.id, 'principal_amount': 150000,
            'interest_rate': 4.5, 'rate_period': 'monthly', 'term_months': 18,
            'calculation_method': 'level', 'date': '2026-12-21',
            'first_payment_date': '2027-02-05',
        }
        vals.update(extra)
        return self.env['lenka.financial.operation'].create(vals)

    def _lines(self, op):
        op.action_generate_schedule()
        return op.schedule_line_ids.sorted('sequence')

    def test_reference_46_days_and_later_installments_match_ordinary_plan(self):
        normal = self._quote()
        expected = self._lines(normal)
        op = self._quote(prorate_first_interest=True)
        lines = self._lines(op)
        self.assertEqual(op.first_interest_start_date, fields.Date.to_date('2026-12-21'))
        self.assertEqual(op.first_interest_days, 46)
        self.assertEqual(len(lines), 18)
        self.assertAlmostEqual(lines[0].interest, 10350, places=2)
        self.assertAlmostEqual(lines[0].capital, 5585.53, places=2)
        self.assertAlmostEqual(lines[0].payment, 15935.53, places=2)
        self.assertAlmostEqual(lines[1].payment, 12335.53, places=2)
        self.assertAlmostEqual(sum(lines.mapped('interest')) - sum(expected.mapped('interest')), 3600, places=2)
        self.assertEqual(lines.mapped('capital'), expected.mapped('capital'))
        self.assertEqual(lines.mapped('date'), expected.mapped('date'))
        for name in ('interest', 'payment', 'opening_balance', 'closing_balance'):
            self.assertEqual(lines[1:].mapped(name), expected[1:].mapped(name))
        self.assertAlmostEqual(sum(lines.mapped('capital')), 150000, places=2)
        self.assertEqual(lines[-1].closing_balance, 0)
        self.assertEqual(lines[-1].date, fields.Date.to_date('2028-07-05'))

    def test_disabled_by_default_even_with_irregular_first_dates(self):
        op = self._quote()
        line = self._lines(op)[0]
        self.assertFalse(op.prorate_first_interest)
        self.assertFalse(op.first_interest_start_date)
        self.assertEqual(op.first_interest_days, 0)
        self.assertAlmostEqual(line.interest, 6750, places=2)
        self.assertAlmostEqual(line.payment, 12335.53, places=2)

    def test_form_proposes_quote_date_when_option_is_enabled(self):
        op = self._quote()
        with Form(op) as form:
            form.prorate_first_interest = True
            self.assertEqual(form.first_interest_start_date, op.date)
        self.assertTrue(op.prorate_first_interest)
        self.assertEqual(op.first_interest_days, 46)

    def test_start_date_can_differ_from_quote_date(self):
        op = self._quote(prorate_first_interest=True, first_interest_start_date='2027-01-06')
        first = self._lines(op)[0]
        self.assertEqual(op.first_interest_days, 30)
        self.assertEqual(first.interest, 6750)
        self.assertAlmostEqual(first.payment, 12335.53, places=2)

    def test_short_first_period_preserves_capital(self):
        op = self._quote(prorate_first_interest=True, first_payment_date='2027-01-05')
        first = self._lines(op)[0]
        self.assertEqual(op.first_interest_days, 15)
        self.assertEqual(first.interest, 3375)
        self.assertAlmostEqual(first.capital, 5585.53, places=2)
        self.assertAlmostEqual(first.payment, 8960.53, places=2)

    def test_month_end_and_leap_year_use_real_days_not_30e_360(self):
        cases = [('2027-01-31', '2027-02-28', 28, 6300),
                 ('2028-01-31', '2028-02-29', 29, 6525),
                 ('2027-03-01', '2027-04-01', 31, 6975)]
        for start, end, days, interest in cases:
            with self.subTest(start=start):
                op = self._quote(prorate_first_interest=True, date=start, first_payment_date=end)
                self.assertEqual(op.first_interest_days, days)
                self.assertEqual(self._lines(op)[0].interest, interest)

    def test_missing_first_due_uses_existing_one_month_fallback(self):
        op = self._quote(prorate_first_interest=True, first_payment_date=False)
        first = self._lines(op)[0]
        self.assertEqual(first.date, fields.Date.to_date('2027-01-21'))
        self.assertEqual(op.first_interest_days, 31)
        self.assertEqual(first.interest, 6975)

    def test_annual_nominal_rate_matches_monthly_rate(self):
        monthly = self._lines(self._quote(prorate_first_interest=True))
        annual = self._lines(self._quote(prorate_first_interest=True, interest_rate=54, rate_period='annual'))
        for name in ('capital', 'interest', 'payment', 'closing_balance'):
            self.assertEqual(monthly.mapped(name), annual.mapped(name))

    def test_zero_interest_keeps_all_capital_and_no_interest(self):
        op = self._quote(prorate_first_interest=True, interest_rate=0)
        lines = self._lines(op)
        self.assertEqual(sum(lines.mapped('interest')), 0)
        self.assertAlmostEqual(sum(lines.mapped('capital')), 150000, places=2)
        self.assertEqual(len(lines), 18)
        self.assertEqual(lines[-1].closing_balance, 0)

    def test_single_installment_uses_full_principal_plus_prorated_interest(self):
        line = self._lines(self._quote(prorate_first_interest=True, term_months=1))[0]
        self.assertEqual(line.capital, 150000)
        self.assertEqual(line.interest, 10350)
        self.assertEqual(line.payment, 160350)
        self.assertEqual(line.closing_balance, 0)

    def test_down_payment_uses_financed_amount_and_rounds_only_at_the_end(self):
        op = self._quote(prorate_first_interest=True, down_payment=50000.01)
        first = self._lines(op)[0]
        self.assertAlmostEqual(op.financed_amount, 99999.99, places=2)
        self.assertAlmostEqual(first.interest, 6900, places=2)
        self.assertAlmostEqual(sum(op.schedule_line_ids.mapped('capital')), 99999.99, places=2)

    def test_zero_or_negative_day_count_rejected_before_any_plan_is_created(self):
        for due in ('2026-12-21', '2026-12-20'):
            with self.subTest(due=due), self.assertRaises(ValidationError), self.cr.savepoint():
                self._quote(prorate_first_interest=True, first_payment_date=due)

    def test_unsupported_operation_and_methods_rejected(self):
        for changes in ({'operation_type': 'financing'}, {'operation_type': 'lease'},
                        {'calculation_method': 'balance'}, {'calculation_method': 'interest_only'},
                        {'calculation_method': 'custom'}, {'calculation_method': 'balloon'},
                        {'calculation_method': 'interest_then_level', 'interest_only_months': 6}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValidationError, 'cuota nivelada'), self.cr.savepoint():
                self._quote(prorate_first_interest=True, **changes)

    def test_enabling_and_disabling_on_editable_quote_requires_fresh_plan(self):
        op = self._quote()
        original = self._lines(op)
        op.write({'prorate_first_interest': True, 'first_interest_start_date': op.date})
        self.assertFalse(op.schedule_line_ids)
        self.assertFalse(original.exists())
        self.assertEqual(self._lines(op)[0].interest, 10350)
        op.prorate_first_interest = False
        self.assertFalse(op.schedule_line_ids)
        self.assertEqual(self._lines(op)[0].interest, 6750)

    def test_editing_prorated_terms_invalidates_only_that_quote(self):
        untouched = self._quote()
        original = self._lines(untouched)
        op = self._quote(prorate_first_interest=True)
        self._lines(op)
        op.first_payment_date = '2027-01-20'
        self.assertFalse(op.schedule_line_ids)
        self.assertEqual(op.first_interest_days, 30)
        self.assertEqual(self._lines(op)[0].interest, 6750)
        self.assertEqual(untouched.schedule_line_ids, original)
        self.assertTrue(original.exists())

    def test_writing_same_values_preserves_existing_plan_ids(self):
        op = self._quote(prorate_first_interest=True)
        original = self._lines(op)
        op.write({'prorate_first_interest': True, 'first_interest_start_date': '2026-12-21',
                  'first_payment_date': '2027-02-05', 'interest_rate': 4.5,
                  'currency_id': self.currency.id})
        self.assertEqual(op.schedule_line_ids, original)
        self.assertTrue(original.exists())

    def test_currency_change_requires_recalculation_of_editable_plan(self):
        op = self._quote(prorate_first_interest=True)
        self._lines(op)
        op.currency_id = self.env.ref('base.USD')
        self.assertFalse(op.schedule_line_ids)
        self.assertEqual(self._lines(op)[0].interest, 10350)

    def test_enabling_and_formalizing_in_same_write_is_rejected(self):
        op = self._quote()
        original = self._lines(op)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            op.write({'prorate_first_interest': True, 'first_interest_start_date': op.date,
                      'state': 'active'})
        self.assertEqual(op.schedule_line_ids, original)
        self.assertFalse(op.prorate_first_interest)

    def test_repeated_generation_is_idempotent_in_amounts_and_creates_no_moves(self):
        op = self._quote(prorate_first_interest=True)
        moves = self.env['account.move'].search_count([])
        names = ['date', 'capital', 'interest', 'payment', 'closing_balance']
        original = self._lines(op)
        before = {name: original.mapped(name) for name in names}
        after = self._lines(op)
        for name in names:
            self.assertEqual(before[name], after.mapped(name))
        self.assertEqual(self.env['account.move'].search_count([]), moves)
        self.assertFalse(op.disbursement_ids)

    def test_approved_legacy_and_prorated_loans_keep_locked_terms(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                op = self._quote(prorate_first_interest=enabled, is_quote=False)
                # A separate guarantor is required by the ordinary approval flow.
                guarantor = self.env['res.partner'].create({'name': 'FICTITIOUS guarantor'})
                op.guarantor_ids = [(6, 0, guarantor.ids)]
                self._lines(op)
                op.action_approve()
                original = op.schedule_line_ids
                before = original.read(['capital', 'interest', 'payment', 'date'])
                for vals in ({'prorate_first_interest': not enabled},
                             {'first_interest_start_date': '2026-12-22'}):
                    with self.assertRaises(ValidationError), self.cr.savepoint():
                        op.write(vals)
                if enabled:
                    with self.assertRaises(ValidationError), self.cr.savepoint():
                        op.action_generate_schedule()
                self.assertEqual(original, op.schedule_line_ids)
                self.assertEqual(before, op.schedule_line_ids.read(['capital', 'interest', 'payment', 'date']))

    def test_quote_pdf_contains_day_basis_and_correct_first_amount(self):
        op = self._quote(prorate_first_interest=True)
        self._lines(op)
        html, _kind = self.env['ir.actions.report']._render_qweb_html(
            'lenka_financiero.action_report_lenka_quote', op.ids)
        self.assertIn(b'46', html)
        self.assertIn(b'Primera cuota con intereses por dias reales / 30', html)
        self.assertIn(b'15,935.53', html)
