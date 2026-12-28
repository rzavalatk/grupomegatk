from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticEmployeeMetadata(TransactionCase):
    def setUp(self):
        super().setUp()
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Employee metadata tests require the isolated synthetic lab')
        self.env.user.sudo().write({'group_ids': [Command.link(self.env.ref('hr.group_hr_manager').id)]})
        self.company = self.env.company
        self.start = fields.Date.today() - timedelta(days=30)
        self.staff = new_test_user(self.env, login='synthetic_metadata_staff', groups='base.group_user',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        self.employee = self.env['hr.employee'].create({'name': 'Synthetic Employee A',
            'company_id': self.company.id, 'user_id': self.staff.id,
            'date_version': self.start, 'contract_date_start': self.start})
        self.other = self.env['hr.employee'].create({'name': 'Synthetic Employee B',
            'company_id': self.company.id, 'date_version': self.start,
            'contract_date_start': self.start})
        self.relation = self.env.ref('hr_employee_updation.employee_relationship_father')

    def test_notice_period_defaults_and_joining_date(self):
        config = self.env['ir.config_parameter'].sudo()
        config.set_bool('hr_employee_updation.notice_period', False)
        config.set_int('hr_employee_updation.no_of_days', 15)
        self.assertEqual(self.env['hr.version']._default_notice_days(), 0)
        config.set_bool('hr_employee_updation.notice_period', True)
        self.assertEqual(self.env['hr.version']._default_notice_days(), 15)
        version = self.employee.create_version({'date_version': fields.Date.today()})
        self.assertEqual(version.contract_date_start, self.start)
        self.assertEqual(self.employee.joining_date, self.start)

    def test_family_metadata_is_not_available_to_other_staff(self):
        family = self.env['hr.employee.family']
        own = family.create({'employee_id': self.employee.id, 'relation_id': self.relation.id,
            'member_name': 'Synthetic relative A'})
        other = family.create({'employee_id': self.other.id, 'relation_id': self.relation.id,
            'member_name': 'Synthetic relative B'})
        staff_family = family.with_user(self.staff)
        self.assertIn(own, staff_family.search([('id', 'in', (own | other).ids)]))
        self.assertNotIn(other, staff_family.search([('id', 'in', (own | other).ids)]))
        with self.assertRaises(AccessError), self.cr.savepoint():
            other.with_user(self.staff).read(['member_name'])
        with self.assertRaises(AccessError), self.cr.savepoint():
            own.with_user(self.staff).write({'member_name': 'Invalid modification'})

    def test_notification_scheduler_is_disabled_and_manual_call_safe(self):
        cron = self.env.ref('hr_employee_updation.ir_con_employee_data_reminder')
        self.assertFalse(cron.active)
        self.employee.write({'id_expiry_date': fields.Date.today(), 'work_email': 'synthetic@example.invalid'})
        self.assertFalse(self.env['hr.employee'].expiry_mail_reminder())


    def test_family_birth_date_retained_without_exposing_chatter(self):
        family = self.env['hr.employee.family']
        date = fields.Date.to_date('2001-02-03')
        own = family.create({'employee_id': self.employee.id, 'relation_id': self.relation.id,
            'member_name': 'Synthetic family date', 'birth_date': date})
        other = family.create({'employee_id': self.other.id, 'relation_id': self.relation.id,
            'member_name': 'Synthetic restricted family date', 'birth_date': date})
        self.assertEqual(own.with_user(self.staff).birth_date, date)
        self.assertNotIn('message_ids', family._fields)
        with self.assertRaises(AccessError), self.cr.savepoint():
            other.with_user(self.staff).read(['birth_date'])
        with self.assertRaises(AccessError), self.cr.savepoint():
            own.with_user(self.staff).write({'birth_date': fields.Date.today()})
