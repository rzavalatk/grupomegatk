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
    def _synthetic_sequence(self, expired=False, start=1, maximum=3):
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
            "padding": 4, "number_next": start, "implementation": "no_gap",
            "code": "out_invoice", "company_id": self.env.company.id,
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
            "move_type": "out_invoice", "partner_id": self.partner_a.id,
            "company_id": self.env.company.id, "journal_id": sequence.journal_id.id,
            "invoice_date": fields.Date.today(), "fiscal_control": True,
            "sequence_ids": sequence.id,
            "invoice_line_ids": [Command.create({
                "product_id": self.product_a.id, "name": "Synthetic fiscal test line",
                "quantity": 1, "price_unit": 100,
            })],
        })

    def test_fictitious_selected_sequence_does_not_duplicate_number(self):
        sequence = self._synthetic_sequence()
        invoice = self._invoice(sequence)
        invoice._compute_internal_number()
        number = invoice.internal_number
        self.assertEqual(number, "QA-FISCAL-0001")
        self.assertEqual(sequence.number_next_actual, 2)
        invoice._compute_internal_number()
        self.assertEqual(invoice.internal_number, number)
        self.assertEqual(sequence.number_next_actual, 2)
        invoice.action_post()
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.internal_number, number)
        self.assertEqual(sequence.number_next_actual, 2)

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
