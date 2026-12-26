from datetime import datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestCashflowForecast(TransactionCase):
    def setUp(self):
        super().setUp()
        # Staging uses a copy of the operational database.  Never delete or
        # reuse its real cash-flow plan in a test: create an isolated company
        # so balances and projections always start at zero.
        self.company = self.env["res.company"].create({
            "name": "Empresa aislada para pruebas de flujo",
        })
        # All actions under test must use this isolated company, including
        # model-level actions that read env.company and role checks.
        self.env = self.env(context=dict(self.env.context, allowed_company_ids=self.company.ids))
        self.env.user.write({'group_ids': [(4, self.env.ref('megatk_cash_flow_forecast.group_cashflow_user').id)]})
        self.plan = self.env["cashflow.plan"].with_company(self.company).create({
            "company_id": self.company.id,
        })
        self.partner = self.env["res.partner"].create({"name": "Cliente de prueba flujo"})

    def _account(self, code, account_type, currency=False):
        return self.env["account.account"].create({
            "name": f"Cuenta de prueba {code}",
            "code": code,
            "account_type": account_type,
            "company_ids": [(6, 0, [self.company.id])],
            "currency_id": currency.id if currency else False,
        })

    def _bank_journal(self, default_account, code="CFB"):
        return self.env["account.journal"].create({
            "name": f"Cheques de prueba {code}",
            "code": code,
            "type": "bank",
            "company_id": self.company.id,
            "default_account_id": default_account.id,
        })

    def test_export_csv_has_correct_raw_content_and_owner(self):
        action = self.plan.action_export_cashflow_excel()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        attachment = self.env['ir.attachment'].search([
            ('res_model', '=', 'cashflow.plan'), ('res_id', '=', self.plan.id),
            ('name', '=', f'flujo_caja_{self.company.name}.csv'),
        ], limit=1)
        self.assertTrue(attachment)
        self.assertEqual(attachment.mimetype, 'text/csv')
        self.assertIn(f'/web/content/{attachment.id}', action['url'])
        content = attachment.raw.content
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        self.assertIn('Concepto;Saldo HNL;Saldo USD;Semana 1', content.decode('utf-8-sig'))

    def test_period_totals_include_manual_expense(self):
        self.env["cashflow.promise"].create({
            "plan_id": self.plan.id, "partner_id": self.partner.id,
            "direction": "receivable", "period": "week_1", "amount": 100,
        })
        self.env["cashflow.promise"].create({
            "plan_id": self.plan.id, "partner_id": self.partner.id,
            "direction": "payable", "period": "week_2", "amount": 40,
        })
        self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id, "name": "Planilla", "period": "week_2", "amount": 60, "recurring": True,
        })
        self.assertEqual(self.plan.receivable_week_1, 100)
        self.assertEqual(self.plan.payable_week_2, 100)
        self.assertEqual(self.plan.total_expected_receivable, 100)
        self.assertEqual(self.plan.total_expected_payable, 100)
        self.assertEqual(self.plan.projected_week_1, 100)
        self.assertEqual(self.plan.projected_week_2, 0)

    def test_other_income_is_separate_and_increases_projection(self):
        income = self.env["cashflow.manual.income"].create({
            "plan_id": self.plan.id,
            "name": "Préstamo para capital de trabajo",
            "income_type": "loan",
            "counterparty_name": "Persona que no existe en Odoo",
            "period": "week_1",
            "amount": 500,
        })
        self.assertFalse(income.partner_id)
        self.assertEqual(income.company_amount, 500)
        self.assertEqual(self.plan.total_expected_receivable, 0)
        self.assertEqual(self.plan.total_expected_financing, 500)
        self.assertEqual(self.plan.total_other_income, 0)
        self.assertEqual(self.plan.financing_week_1, 500)
        self.assertEqual(self.plan.projected_week_1, 500)

    def test_projected_financing_does_not_require_accounting_entry(self):
        financing = self.env["cashflow.manual.income"].create({
            "plan_id": self.plan.id,
            "name": "Préstamo solicitado sin desembolso",
            "income_type": "loan",
            "counterparty_name": "Banco de prueba",
            "state": "requested",
            "period": "week_3",
            "amount": 1000000,
        })
        self.assertFalse(financing.source_move_id)
        self.assertFalse(financing.destination_journal_id)
        self.assertEqual(self.plan.financing_week_3, 1000000)
        self.assertEqual(self.plan.projected_week_1, 0)
        self.assertEqual(self.plan.projected_week_2, 0)
        self.assertEqual(self.plan.projected_week_3, 1000000)

    def test_received_financing_is_not_counted_twice(self):
        financing = self.env["cashflow.manual.income"].create({
            "plan_id": self.plan.id,
            "name": "Préstamo desembolsado",
            "income_type": "loan",
            "state": "confirmed",
            "period": "week_1",
            "amount": 1000,
        })
        self.assertEqual(self.plan.financing_week_1, 1000)
        financing.state = "received"
        self.assertEqual(self.plan.financing_week_1, 0)
        self.assertEqual(self.plan.total_expected_financing, 0)

    def test_bank_cash_and_new_financing_build_weekly_available_cash(self):
        liquidity_account = self._account("CF1001", "asset_cash")
        card_account = self._account("CF2003", "liability_credit_card")
        self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": liquidity_account.id,
            "real_balance": 1000000,
        })
        card_position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "credit_card",
            "account_id": card_account.id,
            "real_balance": 0,
        })
        for values in (
            {
                "name": "Efectivo recibido de tarjeta",
                "income_type": "credit_card_draw",
                "liability_position_id": card_position.id,
                "period": "week_1",
                "amount": 100000,
            },
            {
                "name": "Préstamo nuevo por recibir",
                "income_type": "loan",
                "period": "week_1",
                "amount": 1000000,
            },
        ):
            self.env["cashflow.manual.income"].create({
                "plan_id": self.plan.id,
                **values,
            })
        self.assertEqual(self.plan.total_real_available, 1000000)
        self.assertEqual(self.plan.financing_week_1, 1100000)
        self.assertEqual(self.plan.projected_week_1, 2100000)
        self.assertEqual(card_position.projected_debt, 100000)

    def test_credit_card_and_loan_do_not_reduce_available_cash(self):
        liquidity_account = self._account("CF1002", "asset_cash")
        liability_account = self._account("CF2001", "liability_credit_card")
        self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": liquidity_account.id,
            "real_balance": 1000,
        })
        self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "credit_card",
            "account_id": liability_account.id,
            "real_balance": 400,
        })
        self.assertEqual(self.plan.total_real_available, 1000)
        self.assertEqual(self.plan.projected_balance, 1000)

    def test_existing_bank_position_does_not_flag_itself_as_duplicate(self):
        account = self._account("CF1003", "asset_cash")
        journal = self._bank_journal(account, "CF1")
        position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": journal.id,
            "account_id": account.id,
            "real_balance": 100,
        })
        editable_position = self.env["cashflow.bank.position"].new({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": journal.id,
            "account_id": account.id,
            "real_balance": 100,
        }, origin=position)

        warning = editable_position._onchange_prevent_duplicate_source()

        self.assertFalse(warning)
        self.assertEqual(editable_position.journal_id, journal)

    def test_same_journal_accepts_multiple_specific_accounts(self):
        first_account = self._account("CF1004", "asset_cash")
        second_account = self._account("CF1005", "asset_cash")
        journal = self._bank_journal(first_account, "CF2")
        first_position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": journal.id,
            "account_id": first_account.id,
            "real_balance": 100,
        })
        second_position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": journal.id,
            "account_id": second_account.id,
            "real_balance": 200,
        })

        self.assertEqual(first_position.journal_id, second_position.journal_id)
        self.assertEqual(len(self.plan.bank_position_ids), 2)
        self.assertEqual(self.plan.total_real_available, 300)

    def test_each_bank_position_reads_only_its_selected_account(self):
        first_account = self._account("CF1008", "asset_cash")
        second_account = self._account("CF1009", "asset_cash")
        counterpart = self._account("CF2004", "liability_current")
        bank_journal = self._bank_journal(first_account, "CF4")
        general_journal = self.env["account.journal"].create({
            "name": "Diario general de prueba flujo",
            "code": "CFG",
            "type": "general",
            "company_id": self.company.id,
        })
        move = self.env["account.move"].create({
            "company_id": self.company.id,
            "journal_id": general_journal.id,
            "date": "2026-09-29",
            "line_ids": [
                (0, 0, {"name": "Banco uno", "account_id": first_account.id, "debit": 100}),
                (0, 0, {"name": "Banco dos", "account_id": second_account.id, "debit": 200}),
                (0, 0, {"name": "Contrapartida", "account_id": counterpart.id, "credit": 300}),
            ],
        })
        move.action_post()
        first_position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": bank_journal.id,
            "account_id": first_account.id,
            "real_balance": 100,
        })
        second_position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": bank_journal.id,
            "account_id": second_account.id,
            "real_balance": 200,
        })

        self.assertEqual(first_position.accounting_balance, 100)
        self.assertEqual(second_position.accounting_balance, 200)

    def test_changing_the_journal_never_replaces_the_selected_account(self):
        first_account = self._account("CF1011", "asset_cash")
        second_account = self._account("CF1012", "asset_cash")
        first_journal = self._bank_journal(first_account, "CF5")
        second_journal = self._bank_journal(second_account, "CF6")
        position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": first_journal.id,
            "account_id": first_account.id,
            "real_balance": 0,
        })

        position.write({"journal_id": second_journal.id})

        self.assertEqual(position.account_id, first_account)

    def test_journal_alone_cannot_define_the_ledger_balance(self):
        account = self._account("CF1013", "asset_cash")
        journal = self._bank_journal(account, "CF7")

        with self.assertRaises(ValidationError):
            self.env["cashflow.bank.position"].create({
                "plan_id": self.plan.id,
                "position_type": "liquidity",
                "journal_id": journal.id,
                "real_balance": 0,
            })

    def test_ledger_balance_respects_the_selected_cutoff_date(self):
        bank_account = self._account("CF1010", "asset_cash")
        counterpart = self._account("CF2010", "liability_current")
        journal = self.env["account.journal"].create({
            "name": "Diario corte flujo",
            "code": "CFC",
            "type": "general",
            "company_id": self.company.id,
        })
        move = self.env["account.move"].create({
            "company_id": self.company.id,
            "journal_id": journal.id,
            "date": "2026-09-29",
            "line_ids": [
                (0, 0, {"name": "Banco", "account_id": bank_account.id, "debit": 100}),
                (0, 0, {"name": "Contrapartida", "account_id": counterpart.id, "credit": 100}),
            ],
        })
        move.action_post()
        # A same-day draft must not be counted as an accounting balance.
        draft = self.env["account.move"].create({
            "company_id": self.company.id,
            "journal_id": journal.id,
            "date": "2026-09-29",
            "line_ids": [
                (0, 0, {"name": "Synthetic draft bank", "account_id": bank_account.id, "debit": 300}),
                (0, 0, {"name": "Synthetic draft offset", "account_id": counterpart.id, "credit": 300}),
            ],
        })
        self.assertEqual(draft.state, "draft")
        position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": bank_account.id,
            "rate_date": "2026-09-28",
            "real_balance": 0,
        })

        self.assertEqual(position.accounting_balance, 0)
        position.rate_date = "2026-09-29"
        self.assertEqual(position.accounting_balance, 100)

    def test_new_bank_position_warns_only_for_a_persisted_account(self):
        account = self._account("CF1006", "asset_cash")
        journal = self._bank_journal(account, "CF3")
        self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": journal.id,
            "account_id": account.id,
            "real_balance": 100,
        })
        duplicate = self.env["cashflow.bank.position"].new({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "journal_id": journal.id,
            "account_id": account.id,
            "real_balance": 200,
        })

        warning = duplicate._onchange_prevent_duplicate_source()

        self.assertEqual(warning["warning"]["title"], "Cuenta ya agregada")
        self.assertFalse(duplicate.account_id)
        self.assertEqual(duplicate.journal_id, journal)

    def test_account_currency_is_converted_for_the_company_flow(self):
        usd = self.env.ref("base.USD")
        liquidity_account = self._account("CF1007", "asset_cash", currency=usd)
        position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": liquidity_account.id,
            "real_balance": 100,
        })

        expected = usd._convert(
            100, self.company.currency_id, self.company, position.rate_date
        )
        self.assertEqual(position.currency_id, usd)
        self.assertAlmostEqual(position.real_balance_company, expected, places=2)
        self.assertAlmostEqual(self.plan.total_real_available, expected, places=2)

    def test_direct_credit_card_supplier_payment_affects_debt_not_cash(self):
        card_account = self._account("CF2002", "liability_credit_card")
        card_position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "credit_card",
            "account_id": card_account.id,
            "real_balance": 400,
        })
        self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "payment_method": "credit_card",
            "funding_position_id": card_position.id,
            "period": "week_1",
            "amount": 100,
        })

        self.assertEqual(self.plan.payable_week_1, 0)
        self.assertEqual(self.plan.projected_week_1, 0)
        self.assertEqual(card_position.projected_debt, 500)

        self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Pago de tarjeta",
            "classification": "credit_card_payment",
            "liability_position_id": card_position.id,
            "period": "week_2",
            "amount": 150,
        })
        self.assertEqual(self.plan.payable_week_2, 150)
        self.assertEqual(card_position.projected_debt, 350)

    def test_cancelled_promise_is_excluded_from_projection(self):
        promise = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id, "partner_id": self.partner.id,
            "direction": "receivable", "period": "week_1", "amount": 100,
        })
        promise.action_cancel()
        self.assertEqual(promise.state, "cancelled")
        self.assertEqual(self.plan.total_expected_receivable, 0)

    def test_projection_amounts_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self.env["cashflow.promise"].create({
                "plan_id": self.plan.id, "partner_id": self.partner.id,
                "direction": "receivable", "period": "week_1", "amount": 0,
            })
        with self.assertRaises(ValidationError):
            self.env["cashflow.manual.expense"].create({
                "plan_id": self.plan.id, "name": "Inválido",
                "period": "week_1", "amount": -1,
            })
        with self.assertRaises(ValidationError):
            self.env["cashflow.manual.income"].create({
                "plan_id": self.plan.id, "name": "Inválido",
                "period": "week_1", "amount": 0,
            })

    def test_management_note_updates_projected_collection_latest_note(self):
        promise = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id, "partner_id": self.partner.id,
            "direction": "receivable", "period": "week_2", "amount": 100,
        })
        self.env["cashflow.management.note"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "promise_id": promise.id,
            "note": "Confirmó que pagará el lunes.",
        })
        self.assertEqual(promise.note, "Confirmó que pagará el lunes.")
        self.assertTrue(
            self.partner.message_ids.filtered(
                lambda message: "Confirmó que pagará el lunes" in (message.body or "")
            )
        )

    def test_projected_collection_opens_prefilled_management_and_history(self):
        promise = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id, "partner_id": self.partner.id,
            "direction": "receivable", "period": "week_2", "amount": 100,
        })
        add_action = promise.action_add_management_note()
        history_action = promise.action_open_management_history()
        self.assertEqual(add_action["context"]["default_promise_id"], promise.id)
        self.assertEqual(add_action["context"]["default_partner_id"], self.partner.id)
        self.assertIn(("partner_id", "=", self.partner.id), history_action["domain"])

    def test_management_note_uses_commercial_partner(self):
        child = self.env["res.partner"].create({
            "name": "Sucursal de cobros",
            "parent_id": self.partner.id,
            "type": "invoice",
        })
        note = self.env["cashflow.management.note"].create({
            "company_id": self.company.id,
            "partner_id": child.id,
            "note": "Se contactó a la sucursal.",
        })
        self.assertEqual(note.partner_id, self.partner.commercial_partner_id)

    def test_general_management_note_does_not_replace_invoice_management(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "customer",
        })
        self.env["cashflow.management.note"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "note": "Se envió un mensaje nuevo.",
            "next_action_date": "2026-10-01",
        })
        self.assertFalse(snapshot.last_management)
        self.assertFalse(snapshot.last_management_at)
        self.assertFalse(snapshot.next_action_date)

    def test_classification_is_company_specific(self):
        classification = self.env["cashflow.portfolio.classification"].create({
            "company_id": self.company.id, "partner_id": self.partner.id,
            "direction": "receivable", "classification": "legal",
        })
        self.assertEqual(classification.classification, "legal")

    def test_receivable_accepts_the_operational_classification_catalog(self):
        classification = self.env["cashflow.portfolio.classification"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "supplier",
        })
        self.assertEqual(classification.classification, "supplier")

    def test_payable_rejects_receivable_only_classification(self):
        with self.assertRaises(ValidationError):
            self.env["cashflow.portfolio.classification"].create({
                "company_id": self.company.id,
                "partner_id": self.partner.id,
                "direction": "payable",
                "classification": "legal",
            })

    def test_classification_uses_commercial_partner(self):
        child = self.env["res.partner"].create({
            "name": "Sucursal del cliente",
            "parent_id": self.partner.id,
            "type": "invoice",
        })
        classification = self.env["cashflow.portfolio.classification"].create({
            "company_id": self.company.id,
            "partner_id": child.id,
            "direction": "receivable",
            "classification": "customer",
        })
        self.assertEqual(classification.partner_id, self.partner.commercial_partner_id)

    def test_current_plan_is_separate_for_each_company(self):
        other_company = self.env["res.company"].create({"name": "Otra empresa flujo"})
        other_plan = self.env["cashflow.plan"].with_company(other_company).get_or_create_current_plan()
        self.assertEqual(other_plan.company_id, other_company)
        self.assertNotEqual(other_plan, self.plan)

    def test_snapshot_classification_survives_refresh_source(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "to_reconcile",
        })
        snapshot.write({"classification": "legal"})
        classification = self.env["cashflow.portfolio.classification"].search([
            ("company_id", "=", self.company.id),
            ("partner_id", "=", self.partner.id),
            ("direction", "=", "receivable"),
        ])
        self.assertEqual(classification.classification, "legal")

    def test_snapshot_accounting_values_are_read_only(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "customer",
            "at_day": 100,
        })
        with self.assertRaises(UserError):
            snapshot.write({"at_day": 999})

    def test_manual_expense_uses_company_currency_amount(self):
        expense = self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Alquiler",
            "period": "week_1",
            "currency_id": self.company.currency_id.id,
            "amount": 250,
            "recurring": True,
        })
        self.assertEqual(expense.company_amount, 250)
        self.assertEqual(expense.classification, "other")
        self.assertEqual(expense.obligation_type, "supplier")
        self.assertEqual(self.plan.payable_week_1, 250)

    def test_manual_creditor_expense_is_reported_with_liabilities(self):
        self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Pago extraordinario a acreedor",
            "classification": "other",
            "obligation_type": "creditor",
            "period": "week_2",
            "currency_id": self.company.currency_id.id,
            "amount": 300,
        })
        sections = {
            section["key"]: section
            for section in self.plan._cashflow_report_sections()
        }
        self.assertEqual(sections["liabilities"]["totals"]["week_2"], 300)
        self.assertFalse(sections["unique"]["lines"])

    def test_portfolio_report_separates_unassigned_from_cleanup(self):
        cleanup_partner = self.env["res.partner"].create({"name": "Cuenta por depurar"})
        snapshots = self.env["cashflow.portfolio.snapshot"].create([
            {
                "company_id": self.company.id,
                "partner_id": self.partner.id,
                "direction": "receivable",
                "classification": "unassigned",
                "at_day": 10,
            },
            {
                "company_id": self.company.id,
                "partner_id": cleanup_partner.id,
                "direction": "receivable",
                "classification": "to_reconcile",
                "days_1_30": 20,
            },
        ])
        sections = {
            section["key"]: section
            for section in snapshots.with_context(
                cashflow_report_direction="receivable"
            )._portfolio_report_sections()
        }
        self.assertEqual(sections["unassigned"]["totals"]["total"], 10)
        self.assertEqual(sections["to_reconcile"]["totals"]["total"], 20)

    def test_each_week_exposes_the_previous_projected_balance_as_opening(self):
        self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Salida mayor que el disponible",
            "period": "week_1",
            "amount": 250,
        })
        self.env["cashflow.manual.income"].create({
            "plan_id": self.plan.id,
            "name": "Ingreso de semana dos",
            "income_type": "other",
            "period": "week_2",
            "amount": 50,
        })

        self.assertEqual(self.plan.opening_week_1, 0)
        self.assertEqual(self.plan.projected_week_1, -250)
        self.assertEqual(self.plan.opening_week_2, -250)
        self.assertEqual(self.plan.projected_week_2, -200)
        self.assertEqual(self.plan.opening_week_3, -200)
        self.assertEqual(self.plan.opening_pending, -200)

    def test_filtered_relations_do_not_mix_tabs(self):
        receivable = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "period": "week_1",
            "amount": 100,
        })
        payable = self.env["cashflow.promise"].with_context(
            default_classification="supplier"
        ).create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "period": "week_2",
            "amount": 200,
        })
        unique = self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Pago único",
            "period": "week_1",
            "amount": 10,
            "recurring": False,
        })
        recurring = self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Planilla",
            "reference": "Pago de planilla",
            "period": "week_2",
            "amount": 20,
            "recurring": True,
        })

        self.assertEqual(self.plan.receivable_promise_ids, receivable)
        self.assertEqual(self.plan.payable_promise_ids, payable)
        self.assertEqual(self.plan.unique_expense_ids, unique)
        self.assertEqual(self.plan.recurring_expense_ids, recurring)
        self.assertEqual(recurring.reference, "Pago de planilla")
        self.assertEqual(unique.payment_frequency, "unique")
        recurring.payment_frequency = "unique"
        recurring._inverse_payment_frequency()
        self.assertFalse(recurring.recurring)

    def test_manual_financing_can_be_deleted_when_not_linked_to_accounting(self):
        financing = self.env["cashflow.manual.income"].create({
            "plan_id": self.plan.id,
            "name": "Préstamo de prueba para borrar",
            "income_type": "other",
            "period": "week_1",
            "amount": 100,
        })
        self.assertEqual(self.plan.financing_week_1, 0)
        financing.unlink()
        self.assertFalse(financing.exists())

    def test_deleting_recurring_payment_removes_it_from_all_projection_totals(self):
        payment = self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Pago recurrente para borrar",
            "classification": "services",
            "period": "week_2",
            "amount": 325,
            "recurring": True,
        })
        self.assertEqual(self.plan.payable_week_2, 325)
        payment.unlink()
        self.assertFalse(payment.exists())
        self.assertEqual(self.plan.payable_week_2, 0)
        self.assertFalse(self.plan.recurring_expense_ids)

    def test_payable_management_infers_direction_from_projection(self):
        promise = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "period": "week_3",
            "amount": 275,
        })
        note = self.env["cashflow.management.note"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "promise_id": promise.id,
            "note": "Proveedor confirmó el pago para la semana tres.",
        })
        self.assertEqual(note.direction, "payable")
        self.assertEqual(promise.note, note.note)

    def test_aged_reports_receive_week_amounts_from_the_same_projections(self):
        self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "period": "week_1",
            "amount": 125,
        })
        self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "period": "pending",
            "amount": 75,
        })
        handler = self.env["account.aged.partner.balance.report.handler"].with_company(
            self.company
        )
        amounts = handler._cashflow_week_amounts("receivable")
        partner_amounts = amounts[self.partner.commercial_partner_id.id]
        self.assertEqual(partner_amounts["week_1"], 125)
        self.assertEqual(partner_amounts["pending"], 75)

    def test_aged_report_actions_include_views_for_javascript_action_service(self):
        handler = self.env["cashflow.portfolio.snapshot"].with_company(self.company)
        expected_views = {
            "documents": [(False, "list"), (False, "form")],
            "schedule": [(False, "form")],
            "management": [(False, "form")],
            "history": [(False, "list"), (False, "form")],
        }
        for action_name, views in expected_views.items():
            action = handler.action_from_aged_report(
                self.partner.id, "receivable", action_name
            )
            self.assertEqual(action["views"], views)

    def test_aged_report_edit_actions_open_as_normal_pages(self):
        handler = self.env["cashflow.portfolio.snapshot"].with_company(self.company)
        for action_name in ("schedule", "management"):
            action = handler.action_from_aged_report(
                self.partner.id, "receivable", action_name
            )
            self.assertEqual(action["target"], "current")

    def test_manual_expense_classification_is_required_and_selectable(self):
        expense = self.env["cashflow.manual.expense"].create({
            "plan_id": self.plan.id,
            "name": "Planilla quincenal",
            "classification": "payroll",
            "period": "week_2",
            "amount": 1000,
            "recurring": True,
        })
        self.assertEqual(expense.classification, "payroll")

    def test_snapshot_opens_prefilled_collection_management(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "customer",
        })
        action = snapshot.action_add_management_note()
        self.assertEqual(action["res_model"], "cashflow.management.note")
        self.assertEqual(action["context"]["default_partner_id"], self.partner.id)
        self.assertEqual(action["context"]["default_company_id"], self.company.id)
        self.assertFalse(action["context"]["default_move_id"])
        self.assertEqual(action["context"]["default_scope"], "general")

    def test_aged_management_action_exposes_document_defaults(self):
        action = self.env["cashflow.portfolio.snapshot"].with_company(
            self.company
        ).action_from_aged_report(self.partner.id, "receivable", "management")
        self.assertIn("default_move_id", action["context"])
        self.assertIn("default_scope", action["context"])

    def test_snapshot_opens_prefilled_projection(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "customer",
        })
        action = snapshot.action_schedule_promise()
        self.assertEqual(action["res_model"], "cashflow.promise")
        self.assertEqual(action["context"]["default_partner_id"], self.partner.id)
        self.assertEqual(action["context"]["default_direction"], "receivable")
        self.assertEqual(action["context"]["default_amount"], 0)

    def test_snapshot_projection_defaults_to_current_customer_balance(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "employee_receivable",
            "days_1_30": 250,
        })
        action = snapshot.action_schedule_promise()
        self.assertEqual(action["context"]["default_amount"], 250)

    def test_refresh_one_customer_does_not_remove_other_customer(self):
        other = self.env["res.partner"].create({"name": "Otro cliente flujo"})
        self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "customer",
        })
        other_snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": other.id,
            "direction": "receivable",
            "classification": "customer",
        })
        self.env["cashflow.portfolio.snapshot"].refresh_partner(
            self.company, self.partner
        )
        self.assertTrue(other_snapshot.exists())

    def test_projection_week_badge_updates_without_portfolio_refresh(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "classification": "customer",
        })
        promise = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "period": "week_1",
            "amount": 100,
        })
        self.assertEqual(snapshot.projected_periods, "1")
        promise.write({"period": "week_2"})
        self.assertEqual(snapshot.projected_periods, "2")
        promise.action_cancel()
        self.assertFalse(snapshot.projected_periods)

    def test_partner_opens_integrated_receivable_and_payable_details(self):
        receivable_action = self.partner.action_cashflow_open_receivables()
        payable_action = self.partner.action_cashflow_open_payables()
        self.assertIn(("direction", "=", "receivable"), receivable_action["domain"])
        self.assertIn(("direction", "=", "payable"), payable_action["domain"])
        self.assertEqual(
            receivable_action["context"]["cashflow_report_direction"], "receivable"
        )
        self.assertEqual(
            payable_action["context"]["cashflow_report_direction"], "payable"
        )

    def test_partner_projection_button_opens_promises_not_management_notes(self):
        action = self.partner.action_cashflow_open_promises()
        self.assertEqual(action["res_model"], "cashflow.promise")
        self.assertIn(
            ("commercial_partner_id", "=", self.partner.commercial_partner_id.id),
            action["domain"],
        )

    def test_payables_screen_can_open_manual_or_recurring_expense(self):
        action = self.env[
            "cashflow.portfolio.snapshot"
        ].action_new_manual_expense()
        self.assertEqual(action["res_model"], "cashflow.manual.expense")
        self.assertEqual(action["context"]["default_plan_id"], self.plan.id)
        self.assertEqual(action["context"]["default_period"], "week_1")

    def test_list_header_actions_accept_odoo_web_arguments(self):
        snapshots = self.env["cashflow.portfolio.snapshot"]
        refresh_action = snapshots.action_refresh_current_company([])
        self.assertEqual(refresh_action["tag"], "reload")
        with self.assertRaises(UserError):
            snapshots.action_print_current_company([])

    def test_cancelled_promises_leave_operational_tabs_but_remain_in_history(self):
        promise = self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "period": "week_1",
            "amount": 10,
        })
        self.assertIn(promise, self.plan.receivable_promise_ids)
        promise.action_cancel()
        self.assertNotIn(promise, self.plan.receivable_promise_ids)
        self.assertTrue(promise.exists())
        action = self.plan.action_view_cancelled_promises()
        self.assertIn(("state", "=", "cancelled"), action["domain"])
        promise.action_reactivate()
        self.assertIn(promise, self.plan.receivable_promise_ids)

    def test_payable_classifications_are_split_without_duplicates(self):
        supplier = self.env["res.partner"].create({"name": "Proveedor prueba"})
        creditor = self.env["res.partner"].create({"name": "Acreedor prueba"})
        advance_partner = self.env["res.partner"].create({"name": "Anticipo prueba"})
        Promise = self.env["cashflow.promise"]
        supplier_promise = Promise.with_context(
            default_classification="supplier"
        ).create({
            "plan_id": self.plan.id, "partner_id": supplier.id,
            "direction": "payable", "period": "week_1", "amount": 100,
        })
        creditor_promise = Promise.with_context(
            default_classification="creditor"
        ).create({
            "plan_id": self.plan.id, "partner_id": creditor.id,
            "direction": "payable", "period": "week_2", "amount": 200,
        })
        advance_promise = Promise.with_context(
            default_classification="advance"
        ).create({
            "plan_id": self.plan.id, "partner_id": advance_partner.id,
            "direction": "payable", "period": "week_3", "amount": 300,
        })
        self.assertEqual(self.plan.payable_promise_ids, supplier_promise)
        self.assertEqual(self.plan.creditor_promise_ids, creditor_promise)
        self.assertEqual(self.plan.advance_promise_ids, advance_promise)
        all_split = (
            self.plan.payable_promise_ids
            | self.plan.creditor_promise_ids
            | self.plan.advance_promise_ids
            | self.plan.unclassified_payable_promise_ids
        )
        self.assertEqual(len(all_split), 3)

    def test_creditor_projection_can_be_deleted_without_touching_partner(self):
        creditor = self.env["res.partner"].create({"name": "Acreedor eliminable"})
        promise = self.env["cashflow.promise"].with_context(
            default_classification="creditor"
        ).create({
            "plan_id": self.plan.id,
            "partner_id": creditor.id,
            "direction": "payable",
            "period": "week_1",
            "amount": 250,
        })
        promise.action_delete_projection()
        self.assertFalse(promise.exists())
        self.assertTrue(creditor.exists())

    def test_planned_advance_can_be_deleted_without_touching_partner(self):
        supplier = self.env["res.partner"].create({
            "name": "Proveedor con anticipo eliminable",
        })
        promise = self.env["cashflow.promise"].with_context(
            default_classification="advance",
            default_advance_status="projected",
        ).create({
            "plan_id": self.plan.id,
            "partner_id": supplier.id,
            "direction": "payable",
            "period": "week_1",
            "amount": 250,
        })
        promise.action_delete_projection()
        self.assertFalse(promise.exists())
        self.assertTrue(supplier.exists())

    def test_cashflow_user_can_delete_planned_advance(self):
        cashflow_user = self.env["res.users"].create({
            "name": "Usuario operativo del flujo",
            "login": "cashflow-delete-test",
            "company_id": self.company.id,
            "company_ids": [(6, 0, self.company.ids)],
            "group_ids": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref(
                    "megatk_cash_flow_forecast.group_cashflow_user"
                ).id,
            ])],
        })
        promise = self.env["cashflow.promise"].with_context(
            default_classification="advance",
            default_advance_status="projected",
        ).create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "period": "week_1",
            "amount": 100,
        })
        promise.with_user(cashflow_user).action_delete_planned_advance()
        self.assertFalse(promise.exists())

    def test_depositors_are_available_only_for_inversiones_lenka(self):
        Classification = self.env["cashflow.portfolio.classification"]
        with self.assertRaises(ValidationError):
            Classification.create({
                "company_id": self.company.id,
                "partner_id": self.partner.id,
                "direction": "payable",
                "classification": "depositor",
            })
        self.company.name = "Inversiones Lenka S. de R.L."
        classification = Classification.create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "classification": "depositor",
        })
        self.assertEqual(classification.classification, "depositor")

    def test_payable_pdf_has_separate_depositors_section(self):
        snapshot = self.env["cashflow.portfolio.snapshot"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "classification": "depositor",
            "at_day": 500,
        })
        sections = {
            section["key"]: section
            for section in snapshot.with_context(
                cashflow_report_direction="payable"
            )._portfolio_report_sections()
        }
        self.assertEqual(sections["depositor"]["title"], "Depositantes")
        self.assertEqual(sections["depositor"]["totals"]["total"], 500)

    def test_advance_tracks_pending_balance_and_only_projects_before_delivery(self):
        advance = self.env["cashflow.promise"].with_context(
            default_classification="advance"
        ).create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "period": "week_1",
            "amount": 100,
        })
        self.assertEqual(advance.cash_effect_amount, 100)
        self.assertEqual(advance.advance_pending_amount, 100)
        advance.write({
            "advance_status": "partially_applied",
            "advance_applied_amount": 40,
        })
        self.assertEqual(advance.cash_effect_amount, 0)
        self.assertEqual(advance.advance_pending_amount, 60)
        advance.advance_status = "closed"
        self.assertEqual(advance.state, "cancelled")
        self.assertNotIn(advance, self.plan.advance_promise_ids)

    def test_report_sections_include_column_totals_and_classification_split(self):
        account = self._account("CF1010", "asset_cash")
        self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": account.id,
            "real_balance": 100,
        })
        self.env["cashflow.promise"].create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "receivable",
            "period": "week_1",
            "amount": 25, "classification": "customer",
        })
        sections = {section["key"]: section for section in self.plan._cashflow_report_sections()}
        self.assertEqual(sections["available"]["totals"]["balance_hnl"], 100)
        self.assertEqual(sections["available"]["totals"]["total"], 100)
        self.assertEqual(sections["collections"]["totals"]["week_1"], 25)
        self.assertIn("advances", sections)
        self.assertIn("disbursed_advances", sections)
        self.assertNotIn("unclassified", sections)

    def test_manual_projection_is_never_cancelled_by_refresh(self):
        promise = self.env["cashflow.promise"].with_context(
            default_classification="supplier"
        ).create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "period": "week_1",
            "amount": 100,
        })
        self.plan.action_refresh_open_items()
        self.assertEqual(promise.state, "active")

    def test_planned_advance_is_never_cancelled_by_refresh(self):
        promise = self.env["cashflow.promise"].with_context(
            default_classification="advance"
        ).create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "period": "week_1",
            "amount": 100,
        })
        self.plan.action_refresh_open_items()
        self.assertEqual(promise.state, "active")
        self.assertIn(promise, self.plan.advance_promise_ids)

    def test_advance_tab_overrides_partner_previous_classification(self):
        classification = self.env["cashflow.portfolio.classification"].create({
            "company_id": self.company.id,
            "partner_id": self.partner.commercial_partner_id.id,
            "direction": "payable",
            "classification": "supplier",
        })
        promise = self.env["cashflow.promise"].with_context(
            default_classification="advance",
            default_advance_status="projected",
        ).create({
            "plan_id": self.plan.id,
            "partner_id": self.partner.id,
            "direction": "payable",
            "classification": "supplier",
            "classification_id": classification.id,
            "advance_status": "closed",
            "state": "cancelled",
            "period": "week_1",
            "amount": 100,
        })
        self.assertEqual(promise.classification, "advance")
        self.assertEqual(promise.advance_status, "projected")
        self.assertEqual(promise.state, "active")
        self.assertIn(promise, self.plan.advance_promise_ids)

    def test_advance_tab_shows_advance_before_partner_is_selected(self):
        promise = self.env["cashflow.promise"].with_context(
            default_classification="advance"
        ).new({})
        promise._compute_classification()
        self.assertEqual(promise.classification, "advance")

    def test_report_groups_same_supplier_across_weeks(self):
        Promise = self.env["cashflow.promise"].with_context(
            default_classification="supplier"
        )
        for period, amount in (("week_1", 100), ("week_2", 200)):
            Promise.create({
                "plan_id": self.plan.id,
                "partner_id": self.partner.id,
                "direction": "payable",
                "period": period,
                "amount": amount,
            })
        sections = {
            section["key"]: section
            for section in self.plan._cashflow_report_sections()
        }
        lines = sections["payables"]["lines"]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["week_1"], 100)
        self.assertEqual(lines[0]["week_2"], 200)
        self.assertEqual(lines[0]["total"], 300)

    def test_operational_rows_put_pending_after_week_three(self):
        Promise = self.env["cashflow.promise"].with_context(
            default_classification="supplier"
        )
        records = self.env["cashflow.promise"]
        for period in ("pending", "week_3", "week_1", "week_2"):
            records |= Promise.create({
                "plan_id": self.plan.id,
                "partner_id": self.partner.id,
                "direction": "payable",
                "period": period,
                "amount": 10,
            })
        ordered = self.env["cashflow.promise"].search([
            ("id", "in", records.ids),
        ])
        self.assertEqual(
            ordered.mapped("period"),
            ["week_1", "week_2", "week_3", "pending"],
        )

    def test_removing_bank_position_does_not_delete_ledger_account(self):
        account = self._account("CF1011", "asset_cash")
        position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": account.id,
            "real_balance": 50,
        })
        position.action_remove_from_cashflow()
        self.assertFalse(position.exists())
        self.assertTrue(account.exists())

    def test_bank_reconciliation_capture_uses_flow_balances_and_updates_same_day(self):
        account = self._account("CF1090", "asset_cash")
        position = self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": account.id,
            "real_balance": 200000,
        })
        snapshots = self.plan._capture_bank_reconciliation(
            cutoff_date="2026-11-20", source="manual"
        )
        self.assertEqual(len(snapshots), 1)
        snapshot = snapshots
        self.assertEqual(snapshot.position_id, position)
        self.assertEqual(snapshot.real_balance, 200000)
        self.assertEqual(snapshot.accounting_balance, 0)
        self.assertEqual(snapshot.difference_company, 200000)
        self.assertEqual(snapshot.match_percentage, 0)
        self.assertEqual(snapshot.status, "critical")
        self.assertTrue(snapshot.is_latest)
        dashboard = self.env["cashflow.plan"].with_company(
            self.company
        ).get_bank_status_dashboard_data()
        self.assertEqual(dashboard["totals"]["real"], 200000)
        self.assertEqual(dashboard["totals"]["accounting"], 0)
        self.assertEqual(dashboard["accounts"][0]["status"], "critical")
        self.assertEqual(dashboard["history"][0]["date"], "2026-11-20")

        position.real_balance = 250000
        updated = self.plan._capture_bank_reconciliation(
            cutoff_date="2026-11-20", source="manual"
        )
        self.assertEqual(updated, snapshot)
        self.assertEqual(updated.real_balance, 250000)
        self.assertEqual(self.env["cashflow.bank.reconciliation.snapshot"].search_count([
            ("company_id", "=", self.company.id),
            ("cutoff_date", "=", "2026-11-20"),
        ]), 1)

    def test_weekly_bank_reconciliation_runs_only_friday_after_six_honduras(self):
        account = self._account("CF1091", "asset_cash")
        self.env["cashflow.bank.position"].create({
            "plan_id": self.plan.id,
            "position_type": "liquidity",
            "account_id": account.id,
            "real_balance": 10000,
        })
        Plan = self.env["cashflow.plan"]
        self.assertFalse(Plan._cron_capture_bank_reconciliation(
            now=datetime(2026, 11, 20, 20, 0, 0)
        ))
        self.assertFalse(self.env["cashflow.bank.reconciliation.snapshot"].search([]))

        self.assertTrue(Plan._cron_capture_bank_reconciliation(
            now=datetime(2026, 11, 21, 0, 5, 0)
        ))
        snapshots = self.env["cashflow.bank.reconciliation.snapshot"].search([])
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots.cutoff_date.isoformat(), "2026-11-20")
        self.assertEqual(snapshots.capture_source, "automatic")

        Plan._cron_capture_bank_reconciliation(
            now=datetime(2026, 11, 21, 1, 5, 0)
        )
        self.assertEqual(
            self.env["cashflow.bank.reconciliation.snapshot"].search_count([]), 1
        )

    def test_aged_actions_request_native_edit_mode(self):
        handler = self.env["cashflow.portfolio.snapshot"].with_company(self.company)
        for action_name in ("schedule", "management"):
            action = handler.action_from_aged_report(
                self.partner.id, "receivable", action_name
            )
            self.assertEqual(action["context"]["form_view_initial_mode"], "edit")
