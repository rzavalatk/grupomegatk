from datetime import timedelta

from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestSARAuthorization(TransactionCase):
    def test_fictional_authorization_archive_preserves_access(self):
        manager = new_test_user(self.env, login="synthetic_sar_manager",
                                groups="base.group_user,sar.sar_fiscal_seq_manager")
        restricted = new_test_user(self.env, login="synthetic_sar_restricted",
                                   groups="base.group_user,sar.sar_fiscal_seq_user")
        code_type = self.env["sar.authorization.code.type"].with_user(manager).create({
            "name": "Synthetic type", "description": "Laboratory only",
        })
        authorization = self.env["sar.authorization.code"].with_user(manager).create({
            "name": "SYNTHETIC-NOT-FISCAL",
            "company_id": self.env.company.id,
            "code_type": code_type.id,
            "start_date": "2026-01-01",
            "expiration_date": "2026-12-31",
        })
        self.assertTrue(authorization.active)
        with self.assertRaises(AccessError), self.cr.savepoint():
            authorization.with_user(restricted).action_toggle_active_sar()
        authorization.action_toggle_active_sar()
        self.assertFalse(authorization.active)
        authorization.action_toggle_active_sar()
        self.assertTrue(authorization.active)
        self.assertFalse(authorization.fiscal_sequence_regime_ids)


@tagged("post_install", "-at_install")
class TestSyntheticSARPosting(AccountTestInvoicingCommon):
    def _synthetic_sequence(self, expired=False, start=1, maximum=3,
                            implementation='no_gap', move_type='out_invoice'):
        today = fields.Date.today()
        expires = today - timedelta(days=1) if expired else today + timedelta(days=30)
        groups = [self.env.ref("sar.sar_fiscal_seq_manager")]
        price_role = self.env.ref("precios_megatk.usuario_lista_precio_megatk", raise_if_not_found=False)
        if price_role:
            groups.append(price_role)
        ticket_role = self.env.ref("sistema_de_tickets.tickets_manager", raise_if_not_found=False)
        if ticket_role:
            groups.append(ticket_role)
        self.env.user.write({"group_ids": [Command.link(g.id) for g in groups]})
        code_type = self.env["sar.authorization.code.type"].create({
            "name": "Synthetic fiscal type", "description": "Laboratory only",
        })
        authorization = self.env["sar.authorization.code"].create({
            "name": "SYNTHETIC-NOT-A-REAL-CAI",
            "company_id": self.env.company.id,
            "code_type": code_type.id,
            "start_date": today - timedelta(days=60), "expiration_date": expires,
        })
        journal = self.company_data["default_journal_sale"]
        sequence = self.env["ir.sequence"].create({
            "name": "Synthetic fiscal sequence", "prefix": "QA-FISCAL-",
            "padding": 4, "number_next": start, "implementation": implementation,
            "code": move_type, "company_id": self.env.company.id,
            "journal_id": journal.id, "is_fiscal_sequence": True,
            "cai": authorization.name, "expiration_date": expires,
            "min_value": 1, "max_value": maximum,
            "vitt_min_value": "QA-FISCAL-0001", "vitt_max_value": f"QA-FISCAL-{maximum:04d}",
        })
        self.env["sar.fiscal.sequence.regime"].create({
            "authorization_code_id": authorization.id, "sequence_id": sequence.id,
            "journal_id": journal.id, "_from": 1, "_to": maximum, "actived": True,
        })
        return sequence

    def _invoice(self, sequence):
        return self.env["account.move"].create({
            "move_type": sequence.code, "partner_id": self.partner_a.id,
            "company_id": self.env.company.id, "journal_id": sequence.journal_id.id,
            "invoice_date": fields.Date.today(), "fiscal_control": True,
            "sequence_ids": sequence.id,
            "invoice_line_ids": [Command.create({
                "product_id": self.product_a.id, "name": "Synthetic fiscal test line",
                "quantity": 1, "price_unit": 100,
            })],
        })

    def test_internal_entry_does_not_open_fiscal_configuration(self):
        sequence = self._synthetic_sequence()
        accountant = new_test_user(self.env, login="qa_treasury_without_sar",
                                   groups="base.group_user,account.group_account_manager",
                                   company_id=self.env.company.id, company_ids=[Command.set(self.env.company.ids)])
        self.assertFalse(accountant.has_group('sar.sar_fiscal_seq_manager'))
        self.assertFalse(accountant.has_group('sar.sar_fiscal_seq_user'))
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.env['sar.authorization.code'].with_user(accountant).search([])
        journal = self.env['account.journal'].create({
            'name': 'Synthetic internal SAR isolation', 'code': 'QASR',
            'type': 'general', 'company_id': self.env.company.id,
        })
        moves = self.env['account.move'].with_user(accountant)
        entry = moves.with_context(default_move_type='entry').create({
            'company_id': self.env.company.id, 'journal_id': journal.id,
            'date': fields.Date.today(),
        })
        self.assertEqual(entry.move_type, 'entry')
        self.assertFalse(entry.fiscal_control)
        self.assertFalse(entry.sequence_ids)
        # Omitted move_type must still respect the context fiscal document type.
        with self.assertRaises(AccessError), self.cr.savepoint():
            moves.with_context(default_move_type='out_invoice').create({
                'company_id': self.env.company.id, 'journal_id': sequence.journal_id.id,
                'partner_id': self.partner_a.id,
            })
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_selected_sequence_does_not_duplicate_number(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        invoice._compute_internal_number()
        self.assertFalse(invoice.internal_number)
        self.assertEqual(sequence.number_next_actual, 1)
        # Simulate a number reserved by the old version before migration.
        invoice.internal_number = sequence.next_by_id()
        sequence.invalidate_recordset(["number_next_actual", "number_next"])
        number = invoice.internal_number
        self.assertEqual(number, "QA-FISCAL-0001")
        invoice._compute_internal_number()
        self.assertEqual(invoice.internal_number, number)
        self.assertEqual(sequence.number_next_actual, 2)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.internal_number, number)
        self.assertEqual(sequence.number_next_actual, 2)

    def test_fictitious_batch_standard_range_preflight_no_consumption(self):
        sequence = self._synthetic_sequence(start=3, maximum=3, implementation="standard")
        invoices = self._invoice(sequence) | self._invoice(sequence)
        with self.assertRaisesRegex(UserError, "range"), self.cr.savepoint():
            invoices.action_post()
        self.assertEqual(set(invoices.mapped("state")), {"draft"})
        self.assertFalse(any(invoices.mapped("internal_number")))
        sequence.invalidate_recordset(["number_next_actual", "number_next"])
        self.assertEqual(sequence.number_next_actual, 3)

    def test_fictitious_preissued_last_number_survives_exhaustion(self):
        sequence = self._synthetic_sequence(start=3, maximum=3)
        invoice = self._invoice(sequence)
        invoice.internal_number = sequence.next_by_id()
        sequence.invalidate_recordset(["number_next_actual", "number_next"])
        self.assertEqual(sequence.number_next_actual, 4)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.internal_number, "QA-FISCAL-0003")
        self.assertEqual(sequence.number_next_actual, 4)

    def test_fictitious_range_exhausted_without_consumption(self):
        sequence = self._synthetic_sequence(start=4, maximum=3)
        invoice = self._invoice(sequence)
        with self.assertRaisesRegex(UserError, "range"), self.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        self.assertFalse(invoice.internal_number)
        self.assertEqual(sequence.number_next_actual, 4)

    def test_fictitious_duplicate_legacy_number_rejected(self):
        sequence = self._synthetic_sequence()
        old_invoice = self._invoice(sequence)
        old_invoice.action_post()
        duplicate = self._invoice(sequence)
        duplicate.internal_number = old_invoice.internal_number
        with self.assertRaisesRegex(UserError, "already assigned"), self.cr.savepoint():
            duplicate.action_post()
        self.assertEqual(duplicate.state, "draft")
        self.assertEqual(sequence.number_next_actual, 2)

    def test_fictitious_wrong_journal_rejected(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        sequence.journal_id = self.company_data["default_journal_purchase"]
        with self.assertRaisesRegex(UserError, "journal"), self.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_future_move_does_not_reserve_number(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        future = fields.Date.today() + timedelta(days=5)
        invoice.write({"invoice_date": future, "date": future})
        invoice._post(soft=True)
        self.assertEqual(invoice.state, "draft")
        self.assertFalse(invoice.internal_number)
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_standard_counter_uses_last_number(self):
        sequence = self._synthetic_sequence(start=3, maximum=3, implementation="standard")
        invoice = self._invoice(sequence)
        invoice.action_post()
        self.assertEqual(invoice.internal_number, "QA-FISCAL-0003")
        self.assertEqual(sequence.number_next_actual, 4)
        extra = self._invoice(sequence)
        with self.assertRaisesRegex(UserError, "range"), self.cr.savepoint():
            extra.action_post()
        self.assertEqual(extra.state, "draft")
        self.assertEqual(sequence.number_next_actual, 4)

    def test_fictitious_credit_note_fiscal_number(self):
        sequence = self._synthetic_sequence(move_type="out_refund")
        credit_note = self._invoice(sequence)
        credit_note.action_post()
        self.assertEqual(credit_note.state, "posted")
        self.assertEqual(credit_note.internal_number, "QA-FISCAL-0001")

    def test_fictitious_unlisted_sequence_user_denied(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        other = new_test_user(self.env, login="qa_other_fiscal",
                              groups="base.group_user")
        sequence.user_ids = [Command.link(other.id)]
        with self.assertRaisesRegex(UserError, "not authorized"), self.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_missing_sequence_denied(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        invoice.sequence_ids = False
        with self.assertRaisesRegex(UserError, "Select a fiscal sequence"), self.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_non_fiscal_invoice_unchanged(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        invoice.write({"sequence_ids": False, "fiscal_control": False})
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertFalse(invoice.internal_number)
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_programmatic_post_assigns_valid_fiscal_number(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        self.assertFalse(invoice.internal_number)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.internal_number, "QA-FISCAL-0001")
        self.assertEqual(sequence.number_next_actual, 2)

    def test_fictitious_expired_sequence_cannot_post(self):
        sequence = self._synthetic_sequence(expired=True)
        invoice = self._invoice(sequence)
        # AccessError inherits UserError; a denied ancillary model is not an expiry check.
        with self.assertRaisesRegex((UserError, ValidationError), r"(?i)expir|venc"), self.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        self.assertFalse(invoice.internal_number)
        self.assertEqual(sequence.number_next_actual, 1)

    def test_fictitious_credit_invoice_denied_before_posting(self):
        role = self.env.ref("fields_megatk.factura_credito_manager", raise_if_not_found=False)
        if not role:
            self.skipTest("MEGATK credit module is not installed")
        sequence = self._synthetic_sequence()
        self.assertFalse(self.env.user.has_group("fields_megatk.factura_credito_manager"))
        term = self.env["account.payment.term"].create({
            "name": "QA credit terms", "public": True, "credit": True,
            "company_id": self.env.company.id,
            "line_ids": [Command.create({"value": "percent", "value_amount": 100, "nb_days": 30})],
        })
        invoice = self._invoice(sequence)
        invoice.invoice_payment_term_id = term
        with self.assertRaisesRegex(UserError, "No tienes permisos para validar esta factura"), self.cr.savepoint():
            invoice.action_post()
        self.assertEqual(invoice.state, "draft")
        self.assertFalse(invoice.internal_number)
        self.assertEqual(sequence.number_next_actual, 1)
