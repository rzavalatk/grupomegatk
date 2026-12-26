from odoo.exceptions import AccessError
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
