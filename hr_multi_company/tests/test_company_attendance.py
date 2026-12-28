from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestHRMultiCompany20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a = cls.env.company
        cls.b = cls.env['res.company'].create({'name': 'QA HR foreign company'})
        cls.selected = [cls.a.id, cls.b.id]
        cls.manager = new_test_user(cls.env, login='qa_hr_multi', groups='hr.group_hr_manager,hr_attendance.group_hr_attendance_user,hr_expense.group_hr_expense_user,base.group_multi_company', company_id=cls.a.id, company_ids=[Command.set(cls.selected)])
        cls.worker = new_test_user(cls.env, login='qa_hr_multi_employee', groups='base.group_user,hr_attendance.group_hr_attendance_own_reader', company_id=cls.a.id, company_ids=[Command.set(cls.a.ids)])
        cls.dept_a = cls.env['hr.department'].create({'name': 'QA A department', 'company_id': cls.a.id})
        cls.dept_b = cls.env['hr.department'].with_company(cls.b).create({'name': 'QA B department', 'company_id': cls.b.id})
        cls.employees = cls.env['hr.employee']
        cls.emp_a = cls.employees.create({'name': 'QA A employee', 'company_id': cls.a.id, 'user_id': cls.worker.id, 'department_id': cls.dept_a.id})
        cls.emp_peer = cls.employees.create({'name': 'QA peer', 'company_id': cls.a.id, 'department_id': cls.dept_a.id})
        cls.emp_b = cls.employees.with_company(cls.b).create({'name': 'QA B employee', 'company_id': cls.b.id, 'department_id': cls.dept_b.id})
        cls.start = fields.Datetime.now() - timedelta(hours=3)
        cls.end = cls.start + timedelta(hours=1)
        cls.att = cls.env['hr.attendance']
        cls.att_a, cls.att_peer, cls.att_b = cls.att.create([{'employee_id': emp.id, 'check_in': cls.start, 'check_out': cls.end} for emp in (cls.emp_a, cls.emp_peer, cls.emp_b)])

    def _scope(self, model, company):
        other = self.b if company == self.a else self.a
        return model.with_user(self.manager).with_context(allowed_company_ids=[company.id, other.id])

    def test_attendance_ownership_and_switch(self):
        self.assertEqual(self.att_a.company_id, self.a)
        self.assertEqual(self.att_b.company_id, self.b)
        ids = (self.att_a | self.att_peer | self.att_b).ids
        for company, visible, foreign in ((self.a, self.att_a | self.att_peer, self.att_b), (self.b, self.att_b, self.att_a)):
            model = self._scope(self.att, company)
            self.assertEqual(set(model.search([('id', 'in', ids)]).ids), set(visible.ids))
            with self.assertRaises(AccessError):
                model.browse(foreign.id).read(['check_in'])
        own = self.att.with_user(self.worker).with_context(allowed_company_ids=self.a.ids)
        self.assertEqual(own.search([('id', 'in', ids)]).ids, self.att_a.ids)
        with self.assertRaises(AccessError):
            own.browse(self.att_peer.id).read(['check_in'])

    def test_attendance_create_and_reassignment_denial(self):
        model = self._scope(self.att, self.a)
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.create({'employee_id': self.emp_b.id, 'check_in': self.end + timedelta(minutes=10)})
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.create({'employee_id': self.emp_a.id, 'company_id': self.b.id, 'check_in': self.end+timedelta(minutes=10)})
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.browse(self.att_a.id).write({'employee_id': self.emp_b.id})
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.browse(self.att_a.id).write({'company_id': self.b.id})
        self.assertEqual(self.att_a.company_id, self.a)
        self.assertEqual(self.att_a.employee_id, self.emp_a)

    def test_department_and_expense_company_scope(self):
        departments = self.dept_a | self.dept_b
        for company, visible, foreign in ((self.a, self.dept_a, self.dept_b), (self.b, self.dept_b, self.dept_a)):
            model = self._scope(self.env['hr.department'], company)
            self.assertEqual(model.search([('id', 'in', departments.ids)]).ids, visible.ids)
            with self.assertRaises(AccessError):
                model.browse(foreign.id).read(['name'])
        product = self.env['product.product'].create({'name': 'QA expense service', 'type': 'service', 'can_be_expensed': True, 'company_id': False})
        expenses = self.env['hr.expense']
        exp_a = expenses.with_company(self.a).create({'name': 'QA expense A', 'employee_id': self.emp_a.id, 'company_id': self.a.id, 'product_id': product.id, 'total_amount_currency': 13})
        exp_b = expenses.with_company(self.b).create({'name': 'QA expense B', 'employee_id': self.emp_b.id, 'company_id': self.b.id, 'product_id': product.id, 'total_amount_currency': 15})
        for company, visible, foreign in ((self.a, exp_a, exp_b), (self.b, exp_b, exp_a)):
            model = self._scope(expenses, company)
            self.assertEqual(model.search([('id', 'in', (exp_a|exp_b).ids)]).ids, visible.ids)
            with self.assertRaises(AccessError):
                model.browse(foreign.id).read(['total_amount_currency'])
