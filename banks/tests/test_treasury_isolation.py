from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestTreasuryIsolation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.write({"group_ids": [Command.link(cls.env.ref(x).id) for x in (
            "banks.banks_check_manager", "banks.banks_debit_credit_manager")]})
        cls.company = cls.env.company
        cls.other = cls.env["res.company"].sudo().create({"name": "Treasury synthetic separate company"})
        cls.env.user.write({"company_ids": [Command.link(cls.other.id)]})
        cls.manager = new_test_user(cls.env, login="treasury_lab_manager",
            groups="account.group_account_manager,banks.banks_check_manager,banks.banks_debit_credit_manager",
            company_id=cls.company.id, company_ids=[Command.set([cls.company.id, cls.other.id])])
        cls.viewer = new_test_user(cls.env, login="treasury_lab_reader",
            groups="account.group_account_user,banks.banks_check_user,banks.banks_debit_credit_user",
            company_id=cls.company.id, company_ids=[Command.set([cls.company.id])])
        cls.accounts = {}
        cls.journals = {}
        for company, code in [(cls.company, "TA"), (cls.other, "TB")]:
            env = cls.env["account.account"].sudo().with_company(company)
            accounts = env.create([{
                "name": f"Synthetic treasury {code}{n}", "code": f"{code}00{n}",
                "account_type": "asset_cash", "company_ids": [Command.set(company.ids)],
            } for n in (1, 2)])
            journals = cls.env["account.journal"].sudo().with_company(company).create([{
                "name": f"Synthetic bank {code}{n}", "code": f"{code}{n}", "type": "bank",
                "company_id": company.id, "default_account_id": account.id,
            } for n, account in enumerate(accounts, 1)])
            cls.accounts[company.id] = accounts
            cls.journals[company.id] = journals
        cls.sequence = cls.env["ir.sequence"].create({"name": "Synthetic transfers sequence",
            "code": "transference_banks", "move_type": "transference_banks",
            "journal_id": cls.journals[cls.company.id][0].id, "company_id": cls.company.id,
            "prefix": "LAB-T-", "padding": 4, "number_next": 1})

    def _ctx(self, record, user=None):
        return record.with_user(user or self.manager).with_context(allowed_company_ids=[self.company.id])

    def _transfer(self, company=None, **updates):
        company = company or self.company
        journals = self.journals[company.id]
        return self.env["banks.transferences"].sudo().with_company(company).create({
            "company_id": company.id, "journal_id_out": journals[0].id, "journal_id_in": journals[1].id,
            "date": fields.Date.today(), "total": 1000, "memo": "Synthetic transfer only",
            "currency_id": company.currency_id.id, "currency_rate": 1, "es_moneda_base": True, **updates})

    def _check_debit(self, company, model):
        account = self.accounts[company.id][1]
        values = {"company_id": company.id, "journal_id": self.journals[company.id][0].id,
            "date": fields.Date.today(), "total": 100, "currency_id": company.currency_id.id,
            "currency_rate": 1, "es_moneda_base": True, "name": "Synthetic payee"}
        line = {"account_id": account.id, "name": "Synthetic detail", "amount": 100, "move_type": "debit"}
        if model == "banks.check":
            values.update({"doc_type": "check", "memo": "Synthetic check", "check_lines": [Command.create(line)]})
        else:
            values.update({"doc_type": "debit", "debit_line": [Command.create(line)]})
        return self.env[model].sudo().with_company(company).create(values)

    def test_transfer_balanced_and_revalidation_does_not_duplicate(self):
        transfer = self._ctx(self._transfer())
        transfer.action_validate()
        move = transfer.move_id
        self.assertEqual(transfer.state, "validated")
        self.assertTrue(transfer.number.startswith("LAB-T-"))
        self.assertEqual(move.state, "draft")
        self.assertEqual(move.company_id, self.company)
        self.assertEqual(len(move.line_ids), 2)
        self.assertAlmostEqual(sum(move.line_ids.mapped("debit")), 1000)
        self.assertAlmostEqual(sum(move.line_ids.mapped("credit")), 1000)
        self.assertEqual(move.line_ids.filtered(lambda l: l.debit).account_id, self.accounts[self.company.id][1])
        self.assertEqual(move.line_ids.filtered(lambda l: l.credit).account_id, self.accounts[self.company.id][0])
        before = self.env["account.move"].search_count([])
        number = transfer.number
        transfer.action_validate()
        self.assertEqual(transfer.move_id, move)
        self.assertEqual(transfer.number, number)
        self.assertEqual(self.env["account.move"].search_count([]), before)

    def test_foreign_company_headers_reject_read_and_write(self):
        own_transfer = self._ctx(self._transfer())
        self.assertEqual(own_transfer.read(["total"])[0]["total"], 1000)
        for record in [self._transfer(self.other), self._check_debit(self.other, "banks.check"),
                       self._check_debit(self.other, "banks.debit")]:
            denied = self._ctx(record)
            self.assertFalse(denied.has_access("read"))
            with self.assertRaises(AccessError), self.cr.savepoint():
                denied.read(["total"])
            with self.assertRaises(AccessError), self.cr.savepoint():
                denied.write({"total": 101})

    def test_foreign_company_details_reject_direct_access(self):
        for model, relation in [("banks.check", "check_lines"), ("banks.debit", "debit_line")]:
            own = self._ctx(self._check_debit(self.company, model)[relation])
            self.assertEqual(own.read(["amount"])[0]["amount"], 100)
            denied = self._ctx(self._check_debit(self.other, model)[relation])
            with self.assertRaises(AccessError), self.cr.savepoint():
                denied.read(["amount"])
            with self.assertRaises(AccessError), self.cr.savepoint():
                denied.write({"amount": 101})

    def test_mixed_company_transfer_does_not_create_move(self):
        count = self.env["account.move"].search_count([])
        with self.assertRaises((AccessError, UserError, ValidationError)), self.cr.savepoint():
            mixed = self._ctx(self._transfer(journal_id_in=self.journals[self.other.id][0].id))
            mixed.action_validate()
        self.assertEqual(self.env["account.move"].search_count([]), count)

    def test_restricted_treasury_cannot_modify_headers(self):
        for model in ("banks.check", "banks.debit"):
            record = self._ctx(self._check_debit(self.company, model), self.viewer)
            self.assertEqual(record.read(["total"])[0]["total"], 100)
            with self.assertRaises(AccessError), self.cr.savepoint():
                record.write({"total": 101})
