from odoo import Command
from lxml import etree
from odoo.tools.safe_eval import safe_eval
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from unittest.mock import patch


@tagged('post_install', '-at_install')
class TestLenkaBanks(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.write({'group_ids': [Command.link(cls.env.ref(x).id) for x in [
            'lenka_financiero.group_lenka_manager', 'banks.banks_check_manager']]})
        cls.company = cls.env.company
        cls.partner = cls.env['res.partner'].create({'name': 'Beneficiario prueba bancos'})
        accounts = cls.env['account.account'].create([
            {'name': name, 'code': code, 'account_type': typ, 'company_ids': [Command.set(cls.company.ids)]}
            for name, code, typ in [('Cartera bancos prueba', 'LB001', 'asset_receivable'),
                                    ('Banco A prueba', 'LB002', 'asset_cash'),
                                    ('Banco B prueba', 'LB003', 'asset_cash'),
                                    ('Tarjeta prueba', 'LB004', 'liability_current')]])
        cls.portfolio = accounts[0]
        cls.journals = cls.env['account.journal'].create([
            {'name': 'Banco A prueba', 'code': 'LBA', 'type': 'bank', 'default_account_id': accounts[1].id},
            {'name': 'Banco B prueba', 'code': 'LBB', 'type': 'bank', 'default_account_id': accounts[2].id},
            {'name': 'Tarjeta prueba', 'code': 'LBT', 'type': 'general', 'default_account_id': accounts[3].id},
        ])
        cls.company.write({'lenka_portfolio_account_id': cls.portfolio.id,
                           'lenka_disbursement_journal_id': cls.journals[0].id})
        cls.sequence = cls.env['ir.sequence'].create({
            'name': 'Chequera A prueba', 'code': 'check', 'move_type': 'check',
            'journal_id': cls.journals[0].id, 'company_id': cls.company.id,
            'prefix': 'CK-A-', 'padding': 4, 'number_next': 667,
        })
        cls.env['ir.sequence'].create({
            'name': 'Chequera B prueba', 'code': 'check', 'move_type': 'check',
            'journal_id': cls.journals[1].id, 'company_id': cls.company.id,
            'prefix': 'CK-B-', 'padding': 4, 'number_next': 1,
        })

    def setUp(self):
        super().setUp()
        # PostgreSQL nextval is not rolled back between TransactionCase tests.
        # Each scenario owns its expected physical check numbers.
        self.sequence.number_next_actual = 667

    def _operation(self):
        operation = self.env['lenka.financial.operation'].create({
            'partner_id': self.partner.id, 'operation_type': 'loan', 'principal_amount': 300000,
            'interest_rate': 3.5, 'term_months': 18, 'state': 'contracted', 'is_quote': False,
        })
        self.env['lenka.funding.line'].create({'operation_id': operation.id, 'source_type': 'own', 'amount': 300000})
        return operation

    def _disbursement(self, operation, amount, journal=None, method='check'):
        return self.env['lenka.disbursement'].create({
            'operation_id': operation.id, 'amount': amount, 'payment_method': method,
            'disbursement_journal_id': (journal or self.journals[0]).id,
            'destination_partner_id': self.partner.id,
        })

    def test_two_checks_native_sequence_and_single_cxc_each(self):
        operation = self._operation()
        checks = self._disbursement(operation, 150000) | self._disbursement(operation, 150000)
        checks.action_post()
        before = self.env['account.move'].search_count([])
        checks.action_create_account_move()
        self.assertEqual(self.env['account.move'].search_count([]), before + 2)
        self.assertEqual(set(checks.mapped('bank_check_ids.number')), {'CK-A-0667', 'CK-A-0668'})
        self.assertEqual(checks.mapped('bank_check_ids.move_id'), checks.mapped('move_id'))
        checks.action_create_account_move()
        self.assertEqual(self.env['account.move'].search_count([]), before + 2)
        checks.mapped('move_id').action_post()
        self.assertEqual(operation.pending_disbursement, 0)
        self.assertEqual(sum(checks.mapped('move_id.line_ids').filtered(
            lambda l: l.account_id == self.portfolio).mapped('balance')), 300000)
        self.assertEqual(self.sequence.number_next_actual, 669)
        with self.assertRaises(ValidationError):
            checks[0].bank_check_ids.action_validate()
        with self.assertRaises(ValidationError):
            checks[0].bank_check_ids.generate_asiento()
        # If the optional MEGATK invoice reset layer is present, exercise the
        # native Lenka protection even when the actor holds its reset role.
        role = self.env.ref('fields_megatk.group_reset_invoice_to_draft', raise_if_not_found=False)
        if role:
            self.env.user.write({'group_ids': [Command.link(role.id)]})
        with self.assertRaises(ValidationError):
            checks[0].move_id.button_draft()

    def test_linked_check_cannot_receive_reassigned_detail(self):
        disb = self._disbursement(self._operation(), 300000)
        disb.action_post()
        disb.action_create_account_move()
        linked = disb.bank_check_ids
        unrelated = self.env['banks.check'].create(disb._native_check_values(self.journals[0], 100))
        line = unrelated.check_lines
        before = linked.check_lines.ids
        with self.assertRaises(ValidationError), self.cr.savepoint():
            line.write({'check_id': linked.id})
        self.assertEqual(line.check_id, unrelated)
        self.assertEqual(linked.check_lines.ids, before)

    def test_capital_due_date_keeps_native_check_and_bank_unchanged(self):
        disb = self._disbursement(self._operation(), 300000)
        disb.capital_due_date = '2028-01-15'
        disb.date = '2026-01-15'
        disb.action_post()
        disb.action_create_account_move()
        line = disb.move_id.line_ids.filtered(lambda l: l.account_id == self.portfolio)
        self.assertEqual(str(line.date_maturity), '2028-01-15')
        self.assertEqual(disb.bank_check_ids.number, 'CK-A-0667')
        self.assertEqual(self.sequence.number_next_actual, 668)
        disb.move_id.action_post()
        bank_before = disb.move_id.line_ids.filtered(lambda l: l.account_id != self.portfolio).read(
            ['account_id', 'balance', 'date_maturity'])
        disb._apply_capital_maturity('2028-02-15', 'FICTITIOUS revised accounting maturity')
        self.assertEqual(disb.move_id.line_ids.filtered(lambda l: l.account_id != self.portfolio).read(
            ['account_id', 'balance', 'date_maturity']), bank_before)
        self.assertEqual(self.sequence.number_next_actual, 668)
        self.assertEqual(disb.bank_check_ids.number, 'CK-A-0667')

    def test_mixed_bank_transfer_and_card(self):
        operation = self._operation()
        first = self._disbursement(operation, 100000, self.journals[0], 'transfer')
        second = self._disbursement(operation, 100000, self.journals[1], 'transfer')
        third = self._disbursement(operation, 100000, self.journals[2], 'credit_card')
        records = first | second | third
        records.action_post()
        records.action_create_account_move()
        for disbursement in records:
            self.assertEqual(disbursement.move_id.journal_id, disbursement.disbursement_journal_id)
            credit = disbursement.move_id.line_ids.filtered(lambda l: l.credit)
            self.assertEqual(credit.account_id, disbursement.disbursement_journal_id.default_account_id)
        self.assertEqual(operation.pending_disbursement, 0)

    def _historical(self):
        operation = self._operation()
        disbursement = self._disbursement(operation, 300000)
        disbursement.action_post()
        move = self.env['account.move'].create(disbursement._prepare_disbursement_move())
        disbursement._link_disbursement_move(move)
        move.action_post()
        self.sequence.number_next_actual = 677
        wizard = self.env['lenka.historical.check.wizard'].create({
            'disbursement_id': disbursement.id,
            'line_ids': [Command.create({'check_number': str(n), 'amount': 150000}) for n in (667, 668)],
        })
        return disbursement, wizard

    def test_historical_667_668_no_accounting_or_sequence_change(self):
        disbursement, wizard = self._historical()
        before = self.env['account.move'].search_count([])
        balances = disbursement.move_id.line_ids.mapped('balance')
        wizard.action_register()
        self.assertEqual(self.env['account.move'].search_count([]), before)
        self.assertEqual(disbursement.move_id.line_ids.mapped('balance'), balances)
        self.assertEqual(disbursement.move_id.state, 'posted')
        self.assertEqual(self.sequence.number_next_actual, 677)
        self.assertEqual(set(disbursement.bank_check_ids.mapped('number')), {'CK-A-0667', 'CK-A-0668'})
        self.assertEqual(sum(disbursement.bank_check_ids.mapped('total')), 300000)
        self.assertTrue(all(disbursement.bank_check_ids.mapped('lenka_historical')))
        with self.assertRaises(ValidationError):
            wizard.action_register()
        with self.assertRaises(ValidationError):
            disbursement.bank_check_ids.action_anulate_cheque()
        self.assertTrue(disbursement.move_id.exists())

    def test_historical_total_and_duplicate_number_rejected_atomically(self):
        disbursement, wizard = self._historical()
        wizard.line_ids[0].amount = 1
        with self.assertRaises(ValidationError), self.cr.savepoint():
            wizard.action_register()
        self.assertFalse(disbursement.bank_check_ids)
        wizard.line_ids[0].amount = 150000
        wizard.line_ids[1].check_number = '667'
        with self.assertRaises(ValidationError), self.cr.savepoint():
            wizard.action_register()
        self.assertFalse(disbursement.bank_check_ids)

    def test_card_rejects_bank_journal(self):
        disbursement = self._disbursement(self._operation(), 150000, method='credit_card')
        with self.assertRaises(ValidationError):
            disbursement.action_post()

    def test_method_change_preserves_selected_bank(self):
        disbursement = self._disbursement(self._operation(), 150000, self.journals[1], 'transfer')
        disbursement.payment_method = 'check'
        disbursement._onchange_disbursement_journal()
        self.assertEqual(disbursement.disbursement_journal_id, self.journals[1])

    def test_legacy_applied_without_bank_can_be_cancelled_from_form(self):
        operation = self._operation()
        legacy = self.env['lenka.disbursement'].create({
            'operation_id': operation.id, 'amount': 150000, 'payment_method': 'check',
        })
        legacy.action_post()  # Legacy record, before per-delivery banks were required in the UI.
        self.assertFalse(legacy.disbursement_journal_id)
        view = self.env['lenka.disbursement'].get_view(
            self.env.ref('lenka_financiero.view_lenka_disbursement_form').id, 'form')
        field = etree.fromstring(view['arch']).xpath("//field[@name='disbursement_journal_id']")[0]
        required = field.get('required')
        for method in ('check', 'transfer', 'cash', 'credit_card'):
            self.assertTrue(safe_eval(required, {'state': 'draft', 'payment_method': method}))
            for state in ('posted', 'cancelled'):
                self.assertFalse(safe_eval(required, {'state': state, 'payment_method': method}))
        self.assertFalse(safe_eval(required, {'state': 'draft', 'payment_method': 'refinance_entry'}))
        before = self.env['account.move'].search_count([])
        number_next = self.sequence.number_next_actual
        legacy.action_cancel()
        self.assertEqual(legacy.state, 'cancelled')
        self.assertEqual(operation.pending_disbursement, operation.financed_amount)
        self.assertFalse(legacy.move_id)
        self.assertFalse(legacy.bank_check_ids)
        self.assertEqual(self.env['account.move'].search_count([]), before)
        self.assertEqual(self.sequence.number_next_actual, number_next)

    def test_runtime_guard_protects_posted_check_lines(self):
        disbursement = self._disbursement(self._operation(), 150000)
        disbursement.action_post()
        disbursement.action_create_account_move()
        disbursement.move_id.action_post()
        line = disbursement.move_id.line_ids[:1]
        with self.assertRaisesRegex(ValidationError, 'cheques'):
            line.write({'partner_id': False})
        with self.assertRaisesRegex(ValidationError, 'cheques'):
            line.with_context(check_move_validity=False).unlink()
        with self.assertRaisesRegex(ValidationError, 'cheques'):
            self.env['account.move.line'].create({
                'move_id': disbursement.move_id.id, 'account_id': self.portfolio.id,
                'partner_id': self.partner.id, 'debit': 1, 'credit': 0,
            })

    def test_internal_bridge_rejects_existing_treasury_check(self):
        self.company.lenka_refinance_clearing_journal_id = self.journals[0]
        operation = self._operation()
        move = self.env['account.move'].create({
            'journal_id': self.journals[0].id, 'date': '2026-10-22',
            'line_ids': [Command.create({
                'account_id': self.portfolio.id, 'partner_id': self.partner.id, 'debit': 150000,
            }), Command.create({
                'account_id': self.journals[0].default_account_id.id, 'credit': 150000,
            })],
        })
        move.action_post()
        application = self.env['lenka.disbursement'].create({
            'operation_id': operation.id, 'amount': 150000, 'date': move.date,
            'payment_method': 'refinance_entry', 'destination_partner_id': self.partner.id,
            'refinance_line_id': move.line_ids.filtered(lambda line: line.debit).id,
        })
        with patch.object(type(self.env['banks.check']), 'search_count', return_value=1):
            with self.assertRaisesRegex(ValidationError, 'pago, extracto o cheque'):
                application.action_post()
        self.assertEqual(application.state, 'draft')

    def test_investor_receipts_leave_treasury_counters_untouched(self):
        journal = self.journals[0]
        self.company.write({
            'lenka_investment_journal_id': journal.id,
            'lenka_investor_liability_account_id': self.journals[2].default_account_id.id,
        })
        deposits = self.env['ir.sequence'].create({
            'name': 'FICTITIOUS Treasury deposits', 'code': 'deposit', 'move_type': 'deposit',
            'journal_id': journal.id, 'company_id': self.company.id,
            'prefix': 'DP-FICTITIOUS-', 'padding': 4, 'number_next': 306,
        })
        operation = self._operation()
        first = self._disbursement(operation, 150000)
        first.action_post()
        first.action_create_account_move()
        first.move_id.action_post()
        self.assertEqual(first.move_id.name, 'CK-A-0667')
        check_next = self.sequence.number_next_actual
        deposit_next = deposits.number_next_actual
        check_count = self.env['banks.check'].search_count([])
        investment = self.env['lenka.investment'].create({
            'partner_id': self.partner.id, 'company_id': self.company.id,
            'principal_amount': 1000, 'start_date': '2025-09-01',
            'maturity_date': '2026-09-01', 'passive_rate': 1.5, 'early_withdrawal_rate': 1,
            'rate_period': 'monthly', 'investment_type': 'fixed',
        })
        investment.action_activate()
        investment.action_create_receipt_move()
        additional = self.env['lenka.investment.deposit'].create({
            'investment_id': investment.id, 'journal_id': journal.id,
            'date': '2025-09-20', 'amount': 100, 'reference': 'FICTITIOUS-RECEIPT',
        })
        additional.action_post()
        moves = investment.receipt_move_id | additional.move_id
        names = moves.mapped('name')
        self.assertEqual(len(set(names)), 2)
        self.assertTrue(all(name.startswith('LENKA-REC-') for name in names))
        moves.action_post()
        self.assertEqual(moves.mapped('name'), names)
        self.assertEqual(self.sequence.number_next_actual, check_next)
        self.assertEqual(deposits.number_next_actual, deposit_next)
        self.assertEqual(self.env['banks.check'].search_count([]), check_count)
        second = self._disbursement(operation, 150000)
        second.action_post()
        second.action_create_account_move()
        second.move_id.action_post()
        self.assertEqual(second.move_id.name, 'CK-A-0668')

    def test_bank_collection_keeps_native_check_sequence_available(self):
        income = self.env['account.account'].create({
            'name': 'FICTITIOUS collection interest', 'code': 'LBCI',
            'account_type': 'income', 'company_ids': [Command.set(self.company.ids)],
        })
        self.company.write({'lenka_interest_income_account_id': income.id,
                            'lenka_late_fee_income_account_id': income.id})
        operation = self.env['lenka.financial.operation'].create({
            'partner_id': self.partner.id, 'principal_amount': 100000,
            'interest_rate': 1, 'rate_period': 'monthly', 'term_months': 12,
            'calculation_method': 'interest_only', 'first_payment_date': '2025-01-14',
            'is_quote': False,
        })
        operation.action_generate_schedule()
        operation.state = 'active'
        payment = self.env['lenka.payment'].create({
            'operation_id': operation.id, 'payment_date': '2025-01-14', 'amount': 1000,
            'collection_destination': 'bank', 'collection_journal_id': self.journals[0].id,
        })
        check_count = self.env['banks.check'].search_count([])
        payment.action_apply_and_prepare_collection()
        payment.move_id.action_post()
        self.assertTrue(payment.move_id.name.startswith('LENKA-COB-'))
        self.assertEqual(self.env['banks.check'].search_count([]), check_count)
        self.assertEqual(self.sequence.number_next_actual, 667)
        delivery = self._disbursement(self._operation(), 1000)
        delivery.action_post()
        delivery.action_create_account_move()
        delivery.move_id.action_post()
        self.assertEqual(delivery.move_id.name, 'CK-A-0667')
