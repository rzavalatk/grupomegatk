from base64 import b64decode
from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestEmployeeDocument20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.company = cls.env.company
        cls.other = cls.env['res.company'].create({'name': 'QA Documents other'})
        cls.user = new_test_user(cls.env, login='qa_doc_owner', groups='base.group_user', company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.hr = new_test_user(cls.env, login='qa_doc_hr', groups='hr.group_hr_user', company_id=cls.company.id, company_ids=[Command.set((cls.company | cls.other).ids)])
        cls.employees = cls.env['hr.employee']
        cls.employee = cls.employees.create({'name': 'QA Document Owner', 'user_id': cls.user.id, 'company_id': cls.company.id})
        cls.colleague = cls.employees.create({'name': 'QA Document Colleague', 'company_id': cls.company.id})
        cls.foreign = cls.employees.with_company(cls.other).create({'name': 'QA Document Foreign', 'company_id': cls.other.id})
        cls.documents = cls.env['hr.employee.document']
        cls.own, cls.peer, cls.external = cls.documents.create([{'name': 'QA-DOC-%s' % e.id, 'employee_ref_id': e.id,
            'expiry_date': fields.Date.today()+timedelta(days=10)} for e in (cls.employee, cls.colleague, cls.foreign)])

    def test_employee_reads_only_own_document(self):
        model = self.documents.with_user(self.user).with_context(allowed_company_ids=self.company.ids)
        self.assertEqual(model.search([('id', 'in', (self.own | self.peer | self.external).ids)]).ids, self.own.ids)
        self.assertEqual(model.browse(self.own.id).read(['name'])[0]['name'], self.own.name)
        with self.assertRaises(AccessError):
            model.browse(self.peer.id).read(['name'])
        with self.assertRaises(AccessError), self.cr.savepoint():
            model.browse(self.own.id).write({'description': 'Forbidden'})

    def test_hr_only_active_company(self):
        for company, visible, forbidden in ((self.company, self.own | self.peer, self.external), (self.other, self.external, self.peer)):
            other = self.other if company == self.company else self.company
            model = self.documents.with_user(self.hr).with_context(allowed_company_ids=[company.id, other.id])
            self.assertEqual(set(model.search([('id', 'in', (self.own | self.peer | self.external).ids)]).ids), set(visible.ids))
            with self.assertRaises(AccessError):
                model.browse(forbidden.id).read(['name'])
            with self.assertRaises(AccessError), self.cr.savepoint():
                model.browse(visible[0].id).unlink()

    def test_notification_intervals_and_no_outbound(self):
        expiry = self.own.expiry_date
        self.own.before_days = 2
        for typ, expected in [('single', [0]), ('multi', [-2,0]), ('everyday', [-2,-1,0]), ('everyday_after', [0,1,2])]:
            self.own.notification_type = typ
            self.assertEqual([offset for offset in range(-3,4) if self.own._is_expiry_notification_day(expiry + timedelta(days=offset))], expected)
        before = self.env['mail.mail'].sudo().search_count([])
        self.assertFalse(self.documents.mail_reminder())
        self.assertEqual(self.env['mail.mail'].sudo().search_count([]), before)
        self.assertFalse(self.env.ref('oh_employee_documents_expiry.ir_cron_scheduler_employee_data_reminder').active)

    def test_native_attachment_link_respects_the_document(self):
        attachment = self.env['ir.attachment'].create({'name': 'QA synthetic document.txt', 'type': 'binary', 'raw': b'QA-only', 'res_model': self.documents._name, 'res_id': self.peer.id, 'public': False})
        self.peer.doc_attachment_ids = [Command.link(attachment.id)]
        with self.assertRaises(AccessError):
            attachment.with_user(self.user).with_context(allowed_company_ids=self.company.ids).read(['raw'])
        allowed = attachment.with_user(self.hr).with_context(allowed_company_ids=self.company.ids).read(['raw'])
        raw = allowed[0]['raw']
        # Odoo 20 read() serializes BinaryValue with metadata and base64 content.
        self.assertEqual(b64decode(raw['content']), b'QA-only')
        self.assertEqual(raw['size'], len(b'QA-only'))
        self.assertEqual(raw['filename'], attachment.name)
