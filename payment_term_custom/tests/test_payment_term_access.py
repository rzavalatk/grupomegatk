from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestPaymentTermAccess(TransactionCase):
    def test_restricted_role_preserves_public_filter_and_native_grants(self):
        group = "base.group_user,account.group_account_manager"
        restricted = new_test_user(self.env, login="qa_term_restricted", groups=group + ",payment_term_custom.payment_terms_user_group")
        manager = new_test_user(self.env, login="qa_term_manager", groups=group)
        ordinary = new_test_user(self.env, login="qa_term_ordinary", groups="base.group_user,payment_term_custom.payment_terms_user_group")
        terms = self.env["account.payment.term"]
        public = terms.create({"name": "QA public term", "public": True, "credit": True, "company_id": self.env.company.id})
        private = terms.create({"name": "QA private term", "public": False, "company_id": self.env.company.id})
        domain = [("id", "in", (public | private).ids)]
        self.assertEqual(terms.with_user(restricted).search(domain).ids, public.ids)
        self.assertEqual(set(terms.with_user(manager).search(domain).ids), set((public | private).ids))
        self.assertEqual(terms.with_user(ordinary).search(domain).ids, public.ids)
        with self.assertRaises(AccessError), self.cr.savepoint():
            private.with_user(restricted).write({"name": "QA denied"})
        with self.assertRaises(AccessError), self.cr.savepoint():
            public.with_user(ordinary).write({"name": "QA denied ordinary"})
        public.with_user(restricted).write({"name": "QA allowed"})
        self.assertTrue(public.credit)
