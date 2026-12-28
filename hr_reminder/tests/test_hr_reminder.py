from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestHRReminder20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.company = cls.env.company
        cls.other = cls.env['res.company'].create({'name': 'QA HR other'})
        cls.hr = new_test_user(cls.env, login='qa_reminder_hr', groups='hr.group_hr_user', company_id=cls.company.id, company_ids=[Command.set((cls.company | cls.other).ids)])
        cls.ordinary = new_test_user(cls.env, login='qa_reminder_ordinary', groups='base.group_user', company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.model = cls.env['ir.model']._get('hr.employee')
        cls.field = cls.env['ir.model.fields'].search([('model_id', '=', cls.model.id), ('name', '=', 'create_date')], limit=1)
        cls.reminders = cls.env['hr.reminder']
        cls.vals = {'name': 'QA HR Reminder', 'model_id': cls.model.id, 'field_id': cls.field.id, 'search_by': 'today'}
        cls.own = cls.reminders.create(dict(cls.vals, company_id=cls.company.id))
        cls.foreign = cls.reminders.create(dict(cls.vals, company_id=cls.other.id))

    def _as_hr(self, company=None):
        company = company or self.company
        other = self.other if company == self.company else self.company
        return self.reminders.with_user(self.hr).with_context(allowed_company_ids=[company.id, other.id])

    def test_current_company_and_duplicate_name_are_isolated(self):
        for company, own, foreign in ((self.company, self.own, self.foreign), (self.other, self.foreign, self.own)):
            model = self._as_hr(company)
            self.assertIn(own.id, model._active_reminders().ids)
            self.assertNotIn(foreign.id, model._active_reminders().ids)
            self.assertEqual(model._active_reminder_payload(own.id)[6], own.id)
            self.assertEqual(model._active_reminder_payload(foreign.id), [])

    def test_ordinary_employee_cannot_read_hr_reminders(self):
        model = self.reminders.with_user(self.ordinary).with_context(allowed_company_ids=self.company.ids)
        self.assertFalse(model._active_reminders())
        self.assertEqual(model._active_reminder_payload(self.own.id), [])
        with self.assertRaises(AccessError):
            model.browse(self.own.id).read(['name'])

    def test_date_period_and_expiry(self):
        today = fields.Date.context_today(self.reminders)
        for args, expected in [({'search_by': 'set_period', 'date_from': today-timedelta(days=1), 'date_to': today+timedelta(days=1)}, True), ({'search_by': 'set_date', 'date_set': today+timedelta(days=2), 'days_before': 3}, True), ({'search_by': 'set_date', 'date_set': today+timedelta(days=2), 'days_before': 0}, False), ({'search_by': 'set_date', 'date_set': today-timedelta(days=2), 'days_before': 2, 'expiry_date': today-timedelta(days=1)}, False)]:
            reminder = self.reminders.create(dict(self.vals, **args))
            self.assertEqual(bool(self._as_hr()._active_reminder_payload(reminder.id)), expected)

    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.reminders.create(dict(self.vals, search_by='set_date', date_set=False))
