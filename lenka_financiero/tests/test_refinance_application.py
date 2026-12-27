from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from unittest.mock import patch


@tagged('post_install', '-at_install')
class TestRefinanceApplication(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.write({'group_ids': [Command.link(cls.env.ref('lenka_financiero.group_lenka_manager').id)]})
        cls.company = cls.env.company
        # Explicitly shared synthetic contact: this test must isolate the accounting
        # company/currency guard rather than fail earlier on contact ownership.
        cls.partner = cls.env['res.partner'].create({'name': 'David nuevo - prueba refinanciamiento', 'company_id': False})
        cls.old_partner = cls.env['res.partner'].create({'name': 'Empleado David - prueba'})
        cls.portfolio, cls.clearing, cls.bank = cls.env['account.account'].create([
            {'name': name, 'code': code, 'account_type': account_type,
             'reconcile': True, 'company_ids': [Command.set(cls.company.ids)]}
            for name, code, account_type in [
                ('Cartera prueba refinanciamiento', 'RFIN01', 'asset_receivable'),
                ('Intercambio prueba refinanciamiento', 'RFIN02', 'asset_current'),
                ('Banco prueba refinanciamiento', 'RFIN03', 'asset_cash'),
            ]
        ])
        cls.journal = cls.env['account.journal'].create({
            'name': 'Refinanciamiento prueba', 'code': 'RFIN', 'type': 'general',
            'company_id': cls.company.id, 'default_account_id': cls.bank.id,
        })
        cls.check_journal = cls.journal
        if 'banks.check' in cls.env and cls.env.ref('banks.banks_check_manager', raise_if_not_found=False):
            cls.env.user.write({'group_ids': [Command.link(cls.env.ref('banks.banks_check_manager').id)]})
            bank_account = cls.env['account.account'].create({
                'name': 'Banco cheque ficticio refinanciamiento', 'code': 'RFIN04',
                'account_type': 'asset_cash', 'company_ids': [Command.set(cls.company.ids)],
            })
            cls.check_journal = cls.env['account.journal'].create({
                'name': 'Cheques ficticios refinanciamiento', 'code': 'RFCK', 'type': 'bank',
                'company_id': cls.company.id, 'default_account_id': bank_account.id,
            })
            cls.env['ir.sequence'].create({
                'name': 'Chequera ficticia refinanciamiento', 'code': 'check', 'move_type': 'check',
                'journal_id': cls.check_journal.id, 'company_id': cls.company.id,
                'prefix': 'RF-CK-', 'padding': 4, 'number_next': 668,
            })
        cls.company.write({'lenka_portfolio_account_id': cls.portfolio.id,
                           'lenka_disbursement_journal_id': cls.journal.id})

    def _operation(self):
        operation = self.env['lenka.financial.operation'].create({
            'partner_id': self.partner.id, 'company_id': self.company.id,
            'operation_type': 'loan', 'principal_amount': 75000,
            'interest_rate': 4.5, 'term_months': 60, 'calculation_method': 'level',
            'is_quote': False, 'state': 'contracted', 'contract_signed': True,
        })
        self.env['lenka.funding.line'].create({
            'operation_id': operation.id, 'source_type': 'own', 'amount': 75000,
        })
        return operation

    def _entry(self, partner=None, posted=True, credit_account=None):
        move = self.env['account.move'].create({
            'journal_id': self.journal.id, 'date': '2026-10-22',
            'ref': 'Traslado de refinanciamiento - prueba',
            'line_ids': [Command.create({
                'account_id': self.portfolio.id, 'partner_id': (partner or self.partner).id,
                'debit': 19269.20, 'credit': 0, 'date_maturity': '2026-10-22',
            }), Command.create({
                'account_id': (credit_account or self.clearing).id, 'partner_id': self.old_partner.id,
                'debit': 0, 'credit': 19269.20,
            })],
        })
        if posted:
            move.action_post()
        return move.line_ids.filtered(lambda line: line.debit > 0)

    def _application(self, operation, line):
        return self.env['lenka.disbursement'].create({
            'operation_id': operation.id, 'payment_method': 'refinance_entry',
            'refinance_line_id': line.id, 'date': line.move_id.date,
            'destination_partner_id': self.partner.id, 'amount': 19269.20,
            'reference': line.move_id.name,
        })

    def _cash(self, operation, amount=55730.80):
        return self.env['lenka.disbursement'].create({
            'operation_id': operation.id, 'payment_method': 'check', 'amount': amount,
            'destination_partner_id': self.partner.id, 'reference': 'Cheque prueba 668',
            'disbursement_journal_id': self.check_journal.id,
        })

    def test_75000_activates_without_new_cxc_or_bank_entry(self):
        operation = self._operation()
        operation.action_generate_schedule()
        line = self._entry()
        cash = self._cash(operation)
        cash.action_post()
        cash.action_create_account_move()
        cash.move_id.action_post()
        with self.assertRaises(ValidationError):
            operation.action_activate()
        before = self.env['account.move'].search_count([])
        application = self._application(operation, line)
        application.action_post()
        application.action_post()  # idempotent
        self.assertFalse(application.move_id)
        self.assertEqual(application.refinance_move_id, line.move_id)
        self.assertEqual(self.env['account.move'].search_count([]), before)
        self.assertAlmostEqual(operation.disbursed_amount, 75000, places=2)
        self.assertAlmostEqual(operation.refinance_applied_amount, 19269.20, places=2)
        self.assertAlmostEqual(operation.cash_disbursed_amount, 55730.80, places=2)
        self.assertAlmostEqual(operation.pending_disbursement, 0, places=2)
        self.assertAlmostEqual(sum((line | cash.move_id.line_ids).filtered(
            lambda l: l.account_id == self.portfolio).mapped('balance')), 75000, places=2)
        with self.assertRaises(ValidationError):
            application.action_create_account_move()
        with self.assertRaises(ValidationError):
            application._prepare_disbursement_move()
        operation.action_activate()
        self.assertEqual(operation.state, 'active')
        with self.assertRaises(ValidationError):
            application.action_cancel()

    def test_other_client_and_old_employee_record_rejected(self):
        for partner in [self.old_partner, self.env['res.partner'].create({'name': 'Otro cliente prueba'})]:
            application = self._application(self._operation(), self._entry(partner=partner))
            with self.assertRaises(ValidationError):
                application.action_post()
            self.assertEqual(application.state, 'draft')

    def test_draft_entry_and_cash_counterpart_rejected(self):
        for line in [self._entry(posted=False), self._entry(credit_account=self.bank)]:
            application = self._application(self._operation(), line)
            with self.assertRaises(ValidationError):
                application.action_post()

    def test_designated_internal_bank_bridge_preserves_posted_accounting(self):
        self.journal.write({'type': 'bank'})
        self.company.lenka_refinance_clearing_journal_id = self.journal
        operation = self._operation()
        line = self._entry(credit_account=self.bank)
        self.env['account.move.line'].create({
            'move_id': line.move_id.id, 'account_id': self.bank.id, 'name': 'Zero historical line',
        })
        application = self._application(operation, line)
        self._cash(operation).action_post()
        before = self.env['account.move'].search_count([])
        values = line.move_id.line_ids.read(['account_id', 'partner_id', 'debit', 'credit', 'amount_currency'])
        application.action_post()
        application.action_post()
        self.assertEqual(application.state, 'posted')
        self.assertFalse(application.move_id)
        self.assertEqual(operation.pending_disbursement, 0)
        self.assertEqual(line.move_id.state, 'posted')
        self.assertEqual(line.move_id.line_ids.read(['account_id', 'partner_id', 'debit', 'credit', 'amount_currency']), values)
        self.assertEqual(self.env['account.move'].search_count([]), before)
        self.assertEqual(self.bank.account_type, 'asset_cash')
        self.assertEqual(self.journal.type, 'bank')
        with self.assertRaisesRegex(ValidationError, 'configuracion'):
            self.company.lenka_refinance_clearing_journal_id = False
        application.action_cancel()
        self.company.lenka_refinance_clearing_journal_id = False
        self.assertEqual(line.move_id.state, 'posted')

    def test_internal_bridge_does_not_authorize_another_bank_journal(self):
        self.company.lenka_refinance_clearing_journal_id = self.journal
        other = self.env['account.journal'].create({
            'name': 'Other bank - fictitious', 'code': 'OTHB', 'type': 'bank',
            'default_account_id': self.bank.id,
        })
        line = self._entry(posted=False, credit_account=self.bank)
        line.move_id.journal_id = other
        line.move_id.action_post()
        application = self._application(self._operation(), line)
        with self.assertRaisesRegex(ValidationError, 'contrapartida'):
            application.action_post()
        self.assertEqual(application.state, 'draft')

    def test_internal_bridge_requires_exact_default_account_and_no_real_bank(self):
        self.company.lenka_refinance_clearing_journal_id = self.journal
        line = self._entry(credit_account=self.bank)
        application = self._application(self._operation(), line)
        self.journal.default_account_id = self.clearing
        with self.assertRaisesRegex(ValidationError, 'contrapartida'):
            application.action_post()
        self.journal.default_account_id = self.bank
        bank_account = self.env['res.partner.bank'].create({
            'account_number': 'FICTITIOUS-ONLY-001', 'partner_id': self.company.partner_id.id,
        })
        self.journal.write({'type': 'bank', 'bank_account_id': bank_account.id})
        with self.assertRaisesRegex(ValidationError, 'bancaria real'):
            application.action_post()

    def test_internal_bridge_rejects_linked_payment_or_statement(self):
        self.company.lenka_refinance_clearing_journal_id = self.journal
        for model in ('account.payment', 'account.bank.statement.line'):
            application = self._application(self._operation(), self._entry(credit_account=self.bank))
            with patch.object(type(self.env[model]), 'search_count', return_value=1):
                with self.assertRaisesRegex(ValidationError, 'pago, extracto o cheque'):
                    application.action_post()
            self.assertEqual(application.state, 'draft')

    def test_internal_bridge_configuration_cannot_cross_companies(self):
        other_company = self.env['res.company'].create({'name': 'Other fictitious bridge company'})
        with self.assertRaisesRegex(ValidationError, 'esta empresa'), self.cr.savepoint():
            other_company.lenka_refinance_clearing_journal_id = self.journal
        self.assertFalse(other_company.lenka_refinance_clearing_journal_id)

    def test_internal_bridge_configuration_requires_lenka_manager(self):
        user = new_test_user(self.env, login='lenka_bridge_accountant',
                             groups='account.group_account_manager')
        with self.assertRaisesRegex(AccessError, 'gerente de Lenka'):
            self.company.with_user(user).write({'lenka_refinance_clearing_journal_id': self.journal.id})

    def test_amount_date_currency_and_portfolio_validation(self):
        application = self._application(self._operation(), self._entry())
        for values in [{'amount': 19000}, {'date': '2026-10-23'},
                       {'destination_partner_id': self.old_partner.id}]:
            original = {k: application[k].id if k.endswith('_id') else application[k] for k in values}
            application.write(values)
            with self.assertRaises(ValidationError):
                application.action_post()
            application.write(original)
        self.company.lenka_portfolio_account_id = self.clearing
        with self.assertRaises(ValidationError):
            application.action_post()

    def test_duplicate_line_and_excess_total_rejected(self):
        line = self._entry()
        application = self._application(self._operation(), line)
        application.action_post()
        duplicate = self._application(self._operation(), line)
        with self.assertRaises(ValidationError):
            duplicate.action_post()
        cash = self._cash(application.operation_id, 75000)
        with self.assertRaises(ValidationError):
            cash.action_post()
        self.assertEqual(cash.state, 'draft')

    def test_cancellation_preserves_accounting_and_releases_link(self):
        operation = self._operation()
        line = self._entry()
        application = self._application(operation, line)
        application.action_post()
        application.action_cancel()
        self.assertEqual(line.move_id.state, 'posted')
        self.assertAlmostEqual(line.balance, 19269.20, places=2)
        self.assertAlmostEqual(operation.pending_disbursement, 75000, places=2)
        replacement = self._application(operation, line)
        replacement.action_post()
        self.assertEqual(application.state, 'cancelled')
        self.assertEqual(replacement.state, 'posted')

    def test_protect_linked_accounting_and_applied_details(self):
        # The integrated MEGATK module grants reset-to-draft separately.
        # Exercise Lenka's own safeguard as an authorized synthetic user only.
        role = self.env.ref('fields_megatk.group_reset_invoice_to_draft', raise_if_not_found=False)
        if role:
            self.env.user.write({'group_ids': [(4, role.id)]})
        line = self._entry()
        application = self._application(self._operation(), line)
        application.action_post()
        with self.assertRaises(ValidationError):
            line.move_id.button_draft()
        with self.assertRaises(ValidationError):
            line.move_id._reverse_moves([{'date': '2026-10-29'}])
        with self.assertRaises(ValidationError):
            line.write({'partner_id': self.old_partner.id})
        with self.assertRaises(ValidationError):
            application.write({'refinance_line_id': False})
        with self.assertRaises(ValidationError):
            application.operation_id.write({'partner_id': self.old_partner.id})
        application.action_cancel()
        line.move_id.button_draft()
        self.assertEqual(line.move_id.state, 'draft')

    def test_lenka_user_cannot_create_or_apply_internal_link(self):
        user = new_test_user(self.env, login='lenka_refinance_user',
                             groups='lenka_financiero.group_lenka_user')
        operation, line = self._operation(), self._entry()
        with self.assertRaises(AccessError):
            self.env['lenka.disbursement'].with_user(user).create({
                'operation_id': operation.id, 'payment_method': 'refinance_entry',
                'refinance_line_id': line.id, 'date': line.move_id.date,
                'destination_partner_id': self.partner.id, 'amount': 19269.20,
            })
        application = self._application(operation, line)
        with self.assertRaises(AccessError):
            application.with_user(user).action_post()

    def test_reference_is_preserved_for_checks_and_transfers(self):
        operation = self._operation()
        for method, reference in [('check', 'Cheque 668'), ('transfer', 'Transaccion BP-12345')]:
            cash = self._cash(operation, 100)
            cash.write({'payment_method': method, 'reference': reference})
            cash.action_post()
            self.assertEqual(cash.reference, reference)

    def test_wrong_company_and_currency_are_rejected(self):
        line = self._entry()
        other_company = self.env['res.company'].create({'name': 'Otra empresa prueba refinanciamiento'})
        other_currency = self.env['res.currency'].with_context(active_test=False).search(
            [('id', '!=', self.company.currency_id.id)], limit=1)
        other_currency.active = True
        for overrides in [{'company_id': other_company.id}, {'currency_id': other_currency.id}]:
            values = {
                'partner_id': self.partner.id, 'operation_type': 'loan',
                'principal_amount': 75000, 'interest_rate': 4.5,
                'term_months': 60, 'is_quote': False, 'state': 'contracted',
            }
            values.update(overrides)
            operation = self.env['lenka.financial.operation'].create(values)
            application = self._application(operation, line)
            with self.assertRaises(ValidationError):
                application.action_post()

    def test_link_on_cash_and_internal_funding_source_are_rejected(self):
        operation = self._operation()
        line = self._entry()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['lenka.disbursement'].create({
                'operation_id': operation.id, 'amount': 19269.20,
                'payment_method': 'transfer', 'refinance_line_id': line.id,
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['lenka.disbursement'].create({
                'operation_id': operation.id, 'amount': 19269.20,
                'payment_method': 'refinance_entry', 'refinance_line_id': line.id,
                'funding_line_id': operation.funding_line_ids.id,
            })

    def test_reversed_entry_is_rejected(self):
        line = self._entry()
        line.move_id._reverse_moves([{'date': '2026-10-29'}], cancel=True)
        application = self._application(self._operation(), line)
        with self.assertRaises(ValidationError):
            application.action_post()

    def test_runtime_guard_preserves_create_write_unlink_protection(self):
        line = self._entry()
        application = self._application(self._operation(), line)
        application.action_post()
        with self.assertRaisesRegex(ValidationError, 'refinanciamiento'):
            self.env['account.move.line'].create({
                'move_id': line.move_id.id, 'account_id': self.clearing.id,
                'debit': 1, 'credit': 0,
            })
        with self.assertRaisesRegex(ValidationError, 'refinanciamiento'):
            line.with_context(check_move_validity=False).unlink()
        other_line = self._entry(posted=False)
        other_line.write({'partner_id': self.old_partner.id})
        with self.assertRaisesRegex(ValidationError, 'refinanciamiento'):
            other_line.write({'move_id': line.move_id.id})

    def test_runtime_guard_idempotent_and_composes_with_existing_wrapper(self):
        guard = self.env['lenka.accounting.guard']
        line = self._entry()
        application = self._application(self._operation(), line)
        application.action_post()
        line_class = type(line)
        original = line_class.write
        guard._register_hook()
        guard._register_hook()
        self.assertIs(line_class.write, original)

        def existing_wrapper(records, vals):
            return existing_wrapper.origin(records, vals)
        existing_wrapper.origin = original
        with patch.object(line_class, 'write', existing_wrapper):
            guard._register_hook()
            self.assertIs(line_class.write, existing_wrapper)
            with self.assertRaisesRegex(ValidationError, 'refinanciamiento'):
                line.write({'partner_id': self.old_partner.id})
