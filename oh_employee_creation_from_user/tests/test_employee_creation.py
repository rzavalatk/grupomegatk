from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestEmployeeCreation20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a = cls.env.company
        cls.b = cls.env['res.company'].create({'name': 'QA employee creation foreign'})
        cls.Users = cls.env['res.users'].with_context(no_reset_password=True, tracking_disable=True)
        cls.Employee = cls.env['hr.employee']

    def _vals(self, login, company, group='base.group_user', **extra):
        return dict(name=login, login=login, company_id=company.id,
                    company_ids=[Command.set(company.ids)],
                    group_ids=[Command.set(self.env.ref(group).ids)], **extra)

    def _employees(self, user):
        return self.Employee.with_context(active_test=False).search([('user_id', '=', user.id)])

    def test_opt_in_and_batch_company_scope(self):
        self.assertFalse(self.a.megatk_auto_create_employee)
        no = self.Users.create(self._vals('qa_user_no_auto', self.a))
        self.assertFalse(self._employees(no))
        self.a.megatk_auto_create_employee = True
        a, b, portal, skipped = self.Users.create([
            self._vals('qa_user_auto_a', self.a),
            self._vals('qa_user_auto_b', self.b),
            self._vals('qa_user_auto_portal', self.a, 'base.group_portal'),
            self._vals('qa_user_auto_skip', self.a, create_employee=False),
        ])
        employee = self._employees(a)
        self.assertEqual(len(employee), 1)
        self.assertEqual(employee.company_id, self.a)
        self.assertEqual(a.with_company(self.a).employee_id, employee)
        self.assertFalse(self._employees(b))
        self.assertFalse(self._employees(portal))
        self.assertFalse(self._employees(skipped))
        self.assertFalse(employee.private_street)

    def test_explicit_native_create_and_bind(self):
        self.a.megatk_auto_create_employee = True
        existing = self.Employee.create({'name': 'QA existing unlinked', 'company_id': self.a.id})
        one = self.Users.create(self._vals('qa_user_native_link', self.a, create_employee_id=existing.id))
        two = self.Users.create(self._vals('qa_user_native_create', self.a, create_employee=True))
        self.assertEqual(self._employees(one), existing)
        self.assertEqual(len(self._employees(two)), 1)
        self.assertEqual(self._employees(two).company_id, self.a)
        foreign = self.Employee.with_company(self.b).create({'name': 'QA foreign unlinked', 'company_id': self.b.id})
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.Users.create(self._vals('qa_user_native_foreign', self.a, create_employee_id=foreign.id))
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.Users.create(self._vals('qa_user_native_duplicate', self.a, create_employee_id=existing.id))
        self.assertFalse(foreign.user_id)
        self.assertEqual(existing.user_id, one)

    def test_external_explicit_create_rejected(self):
        self.a.megatk_auto_create_employee = True
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.Users.create(self._vals('qa_user_portal_explicit', self.a, 'base.group_portal', create_employee=True))
        self.assertFalse(self.Users.search([('login', '=', 'qa_user_portal_explicit')]))
