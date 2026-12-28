from datetime import timedelta
from base64 import b64decode
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestAnnouncements20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a = cls.env.company
        cls.b = cls.env['res.company'].create({'name': 'QA Announcement B'})
        allowed = [Command.set((cls.a | cls.b).ids)]
        cls.manager = new_test_user(cls.env, login='qa_ann_manager', groups='hr.group_hr_manager,base.group_multi_company', company_id=cls.a.id, company_ids=allowed)
        cls.officer = new_test_user(cls.env, login='qa_ann_officer', groups='hr.group_hr_user,base.group_multi_company', company_id=cls.a.id, company_ids=allowed)
        cls.worker = new_test_user(cls.env, login='qa_ann_worker', groups='base.group_user,base.group_multi_company', company_id=cls.a.id, company_ids=allowed)
        cls.no_employee = new_test_user(cls.env, login='qa_ann_noemployee', groups='base.group_user', company_id=cls.a.id, company_ids=[Command.set(cls.a.ids)])
        cls.dept = cls.env['hr.department'].create({'name': 'QA Announcement Dept', 'company_id': cls.a.id})
        cls.job = cls.env['hr.job'].create({'name': 'QA Announcement Job', 'company_id': cls.a.id, 'department_id': cls.dept.id})
        cls.emp = cls.env['hr.employee'].create({'name': 'QA Announcement Worker', 'company_id': cls.a.id, 'user_id': cls.worker.id, 'department_id': cls.dept.id, 'job_id': cls.job.id})
        cls.peer = cls.env['hr.employee'].create({'name': 'QA Announcement Peer', 'company_id': cls.a.id})
        cls.foreign = cls.env['hr.employee'].with_company(cls.b).create({'name': 'QA Foreign Worker', 'company_id': cls.b.id, 'user_id': cls.worker.id})
        cls.ann = cls.env['hr.announcement']
        cls.today = fields.Date.today()

    def _model(self, user, company=None):
        company = company or self.a
        other = self.b if company == self.a else self.a
        return self.ann.with_user(user).with_context(allowed_company_ids=[company.id, other.id] if self.b in user.company_ids else company.ids)

    def _new(self, **vals):
        company = vals.pop('company', self.a)
        data = {'announcement_reason': 'QA synthetic', 'date_start': self.today, 'date_end': self.today + timedelta(days=1)}
        data.update(vals)
        return self._model(self.manager, company).create(data)

    def _approve(self, record):
        record.action_sent_announcement()
        record.action_approve_announcement()
        return record

    def test_audience_company_and_date_filter(self):
        general = self._approve(self._new(is_announcement=True))
        own = self._approve(self._new(announcement_type='employee', employee_ids=[Command.link(self.emp.id)]))
        department = self._approve(self._new(announcement_type='department', department_ids=[Command.link(self.dept.id)]))
        job = self._approve(self._new(announcement_type='job_position', position_ids=[Command.link(self.job.id)]))
        peer = self._approve(self._new(announcement_type='employee', employee_ids=[Command.link(self.peer.id)]))
        expired = self._approve(self._new(is_announcement=True, date_start=self.today-timedelta(days=5), date_end=self.today-timedelta(days=1)))
        future = self._approve(self._new(is_announcement=True, date_start=self.today+timedelta(days=1)))
        draft = self._new(is_announcement=True)
        foreign = self._approve(self._new(company=self.b, is_announcement=True))
        ids = [r.id for r in (general, own, department, job, peer, expired, future, draft, foreign)]
        model = self._model(self.worker)
        self.assertEqual(set(model.search([('id','in',ids)]).ids), {general.id, own.id, department.id, job.id})
        for record in (peer, expired, future, draft, foreign):
            with self.assertRaises(AccessError):
                model.browse(record.id).read(['announcement_reason'])
        self.assertEqual(self._model(self.worker,self.b).search([('id','in',ids)]).ids, foreign.ids)
        self.assertFalse(self._model(self.no_employee).search([('id','in',ids)]))
        employee = self.emp.with_user(self.manager).with_context(allowed_company_ids=[self.a.id,self.b.id])
        self.assertEqual(set(employee._matching_announcements().ids), {general.id, own.id, department.id, job.id})
        self.assertEqual(employee.announcement_count, 4)

    def test_role_guards_and_cross_company_recipient(self):
        officer = self._model(self.officer)
        draft = officer.create({'announcement_reason':'QA request','is_announcement': True})
        with self.assertRaises(AccessError), self.cr.savepoint():
            draft.write({'state':'approved'})
        draft.action_sent_announcement()
        with self.assertRaises(AccessError), self.cr.savepoint():
            draft.action_approve_announcement()
        with self.assertRaises(UserError), self.cr.savepoint():
            draft.write({'announcement_reason':'QA changed'})
        self._model(self.manager).browse(draft.id).action_approve_announcement()
        self.assertEqual(draft.state,'approved')
        with self.assertRaises(AccessError), self.cr.savepoint():
            self._model(self.worker).browse(draft.id).write({'announcement_reason':'forbidden'})
        with self.assertRaises((ValidationError,AccessError)), self.cr.savepoint():
            self._new(announcement_type='employee', employee_ids=[Command.link(self.foreign.id)])
        with self.assertRaises(AccessError):
            self._model(self.manager,self.b).browse(draft.id).read(['announcement_reason'])

    def test_expiry_and_private_attachment_no_outbound(self):
        before = self.env['mail.mail'].sudo().search_count([])
        own = self._new(announcement_type='employee', employee_ids=[Command.link(self.emp.id)])
        attachment = self.env['ir.attachment'].create({'name':'QA synthetic announcement.txt','raw':b'QA confidential','res_model':'hr.announcement','res_id':own.id,'public':False})
        own.write({'attachment_id':[Command.link(attachment.id)]})
        self._approve(own)
        self.assertEqual(b64decode(attachment.with_user(self.worker).with_context(allowed_company_ids=self.a.ids).read(['raw'])[0]['raw']['content']),b'QA confidential')
        with self.assertRaises(AccessError):
            attachment.with_user(self.no_employee).with_context(allowed_company_ids=self.a.ids).read(['raw'])
        expired = self._approve(self._new(is_announcement=True,date_start=self.today-timedelta(days=2),date_end=self.today-timedelta(days=1)))
        foreign = self._approve(self._new(company=self.b,is_announcement=True,date_start=self.today-timedelta(days=2),date_end=self.today-timedelta(days=1)))
        self._model(self.manager).get_expiry_state()
        self.assertEqual(expired.state,'expired')
        self.assertEqual(foreign.state,'approved')
        self.assertEqual(self.env['mail.mail'].sudo().search_count([]),before)
        self.assertFalse(self.env.ref('hr_reward_warning.ir_cron_hr_announcement_expiry_date').active)
