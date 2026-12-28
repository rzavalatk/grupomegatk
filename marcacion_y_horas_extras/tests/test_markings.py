from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestMarkings20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a=cls.env.company
        cls.b=cls.env['res.company'].create({'name':'QA markings B'})
        cls.manager=new_test_user(cls.env,login='qa_mark_mgr',groups='hr.group_hr_manager,base.group_multi_company',company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])
        cls.officer=new_test_user(cls.env,login='qa_mark_officer',groups='hr.group_hr_user',company_id=cls.a.id,company_ids=[Command.set(cls.a.ids)])
        cls.aemp=cls.env['hr.employee'].create({'name':'QA marking A','company_id':cls.a.id})
        cls.bemp=cls.env['hr.employee'].with_company(cls.b).create({'name':'QA marking B','company_id':cls.b.id})
        cls.model=cls.env['hr.employee.markings'].with_user(cls.manager).with_context(allowed_company_ids=[cls.a.id,cls.b.id])
        cls.day=fields.Date.today()

    def _vals(self,emp,hour):
        return {'employee':emp.id,'date':self.day,'hour':hour}

    def test_distinct_recorded_marks_only(self):
        self.model.create([self._vals(self.aemp,h) for h in ['17:00:00','08:00:00','12:00:00','08:00:00','00:00:00']])
        row=self.model._observations(self.day,self.day)[0]
        self.assertEqual((row['first'],row['last'],row['distinct']),('08:00:00','17:00:00',3))
        self.assertTrue(row['review'])
        self.assertEqual(self.model.search_count([('employee','=',self.aemp.id)]),5)

    def test_company_scope_and_explicit_input(self):
        first=self.model.create(self._vals(self.aemp,'09:00:00'))
        switched=self.model.with_context(allowed_company_ids=[self.b.id,self.a.id])
        other=switched.create(self._vals(self.bemp,'09:00:00'))
        self.assertFalse(self.model.search([('id','=',other.id)]))
        with self.assertRaises(AccessError):
            self.model.browse(other.id).read(['hour'])
        with self.assertRaises(AccessError),self.cr.savepoint():
            first.write({'employee':self.bemp.id})
        with self.assertRaises(ValidationError),self.cr.savepoint():
            self.model.with_context(default_hour='08:00:00').create({'employee':self.aemp.id,'date':self.day})
        with self.assertRaises(ValidationError),self.cr.savepoint():
            self.model.create(self._vals(self.aemp,'25:00:00'))
        officer=self.model.with_user(self.officer).with_context(allowed_company_ids=self.a.ids)
        self.assertEqual(officer.browse(first.id).read(['hour'])[0]['hour'],'09:00:00')
        with self.assertRaises(AccessError),self.cr.savepoint():
            officer.create(self._vals(self.aemp,'10:00:00'))
        self.assertFalse(switched.search([('id','=',first.id)]))

    def test_no_placeholder_or_inferred_overtime(self):
        with self.assertRaises(UserError):
            self.env['making.inside'].create_marking([{'marking_ids':[self.aemp.id]}])
        self.model.create(self._vals(self.aemp,'10:00:00'))
        row=self.model._observations(self.day,self.day)[0]
        self.assertTrue(row['review'])
        self.assertEqual(row['last'],'')
        self.assertNotIn('overtime',row)
        with self.assertRaises(UserError):
            self.env['camaro.cuatrero'].filter_camaron_cuatrero([])

    def test_review_stays_in_company(self):
        self.model.create(self._vals(self.aemp,'10:00:00'))
        wizard=self.model.env['camaro.cuatrero'].create({'date_init':self.day,'date_end':self.day})
        wizard.action_review()
        self.assertIn('QA marking A',wizard.result)
        switched=wizard.with_context(allowed_company_ids=[self.b.id,self.a.id])
        with self.assertRaises(AccessError):
            switched.read(['result'])
        with self.assertRaises(AccessError),self.cr.savepoint():
            wizard.write({'result':'fabricated'})
