from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestEmployeeTransfer20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.source = cls.env.company
        cls.destination = cls.env['res.company'].create({'name': 'QA Transfer Destination'})
        cls.third = cls.env['res.company'].create({'name': 'QA Transfer Unrelated'})
        cls.manager = new_test_user(cls.env, login='qa_transfer_manager', groups='hr.group_hr_manager,base.group_multi_company', company_id=cls.source.id, company_ids=[Command.set((cls.source | cls.destination).ids)])
        cls.officer = new_test_user(cls.env, login='qa_transfer_officer', groups='hr.group_hr_user,base.group_multi_company', company_id=cls.source.id, company_ids=[Command.set((cls.source | cls.destination).ids)])
        cls.dest_only = new_test_user(cls.env, login='qa_transfer_dest_only', groups='hr.group_hr_manager', company_id=cls.destination.id, company_ids=[Command.set(cls.destination.ids)])
        cls.today = fields.Date.context_today(cls.env['employee.transfer'])
        cls.start = cls.today - timedelta(days=30)
        cls.employee = cls.env['hr.employee'].create({'name': 'QA transfer fictitious', 'company_id': cls.source.id,
            'identification_id': 'QA-ID-TRANSFER', 'sex': 'female', 'date_version': cls.start, 'contract_date_start': cls.start})
        cls.model = cls.env['employee.transfer'].with_user(cls.manager).with_context(allowed_company_ids=[cls.source.id, cls.destination.id])

    def _draft(self, employee=None, destination=None):
        return self.model.create({'employee_id': (employee or self.employee).id, 'transfer_company_id': (destination or self.destination).id, 'transfer_date': self.today})

    def _destination_transfer(self, record):
        return record.with_context(allowed_company_ids=[self.destination.id, self.source.id])

    def test_management_and_company_separation(self):
        transfer = self._draft()
        denied = transfer.with_user(self.officer).with_context(allowed_company_ids=[self.source.id, self.destination.id])
        self.assertEqual(denied.read(['name'])[0]['name'], transfer.name)
        with self.assertRaises(AccessError), self.cr.savepoint():
            denied.action_transfer()
        with self.assertRaises(AccessError), self.cr.savepoint():
            transfer.write({'state': 'done'})
        with self.assertRaises(AccessError):
            transfer.with_user(self.dest_only).with_context(allowed_company_ids=self.destination.ids).read(['name'])
        with self.assertRaises(AccessError), self.cr.savepoint():
            self._draft(destination=self.third)
        with self.assertRaises(UserError), self.cr.savepoint():
            self._draft(destination=self.source)
        self.assertTrue(self.employee.active)

    def test_confirm_receive_and_finalize_preserve_source_history(self):
        transfer = self._draft()
        with self.assertRaises(UserError), self.cr.savepoint():
            transfer.action_receive_employee()
        transfer.action_transfer()
        with self.assertRaises(UserError), self.cr.savepoint():
            transfer.action_receive_employee()
        dest = self._destination_transfer(transfer)
        result = dest.action_receive_employee()
        self.assertEqual(result['res_model'], 'hr.employee')
        self.assertEqual(dest.employee_id.company_id, self.destination)
        self.assertEqual(dest.old_employee_id, self.employee)
        self.assertFalse(self.employee.active)
        self.assertEqual(self.employee.contract_date_start, self.start)
        self.assertEqual(self.employee.contract_date_end, self.today - timedelta(days=1))
        self.assertEqual(dest.employee_id.identification_id, 'QA-ID-TRANSFER')
        self.assertEqual(dest.employee_id.sex, self.employee.sex)
        self.assertEqual(dest.source_company_id, self.source)
        with self.assertRaises(UserError), self.cr.savepoint():
            dest.action_receive_employee()
        with self.assertRaises(UserError), self.cr.savepoint():
            dest.action_complete_transfer()
        target = dest.employee_id.with_company(self.destination)
        target.check_no_existing_contract(self.today)
        version = target.create_contract(self.today)
        dest.action_complete_transfer()
        self.assertEqual(dest.state, 'done')
        self.assertEqual(version.emp_transfer, dest)

    def test_cancel_pre_receipt_no_employee_changes(self):
        transfer = self._draft()
        transfer.action_transfer()
        transfer.cancel_transfer()
        self.assertEqual(transfer.state, 'cancel')
        self.assertTrue(self.employee.active)
        self.assertFalse(self.employee.contract_date_end)
        with self.assertRaises(UserError), self.cr.savepoint():
            self._destination_transfer(transfer).action_receive_employee()

    def test_two_pending_requests_cannot_receive_same_employee_twice(self):
        first, second = self._draft(), self._draft()
        first.action_transfer()
        second.action_transfer()
        destination = self._destination_transfer(first)
        destination.action_receive_employee()
        with self.assertRaises(UserError), self.cr.savepoint():
            self._destination_transfer(second).action_receive_employee()
        self.assertFalse(second.old_employee_id)
        self.assertFalse(self.employee.active)
