from datetime import timedelta
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestPermission20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a=cls.env.company
        cls.b=cls.env['res.company'].create({'name':'QA permission B'})
        cls.worker=new_test_user(cls.env,login='qa_permission_worker',groups='permisos.permiso_user,hr_holidays.group_hr_holidays_employee',
            company_id=cls.a.id,company_ids=[Command.set(cls.a.ids)])
        cls.manager=new_test_user(cls.env,login='qa_permission_manager',groups='permisos.permiso_admin,hr.group_hr_manager,base.group_multi_company',
            company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])
        start=fields.Date.today()-timedelta(days=365)
        cls.own=cls.env['hr.employee'].create({'name':'QA permission employee','company_id':cls.a.id,'user_id':cls.worker.id,
            'contract_date_start':start,'date_version':start,'permisos_dias':9,'permisos_horas':3,'permisos_minutos':15})
        cls.peer=cls.env['hr.employee'].create({'name':'QA permission peer','company_id':cls.a.id,
            'contract_date_start':start,'date_version':start})
        cls.day=fields.Date.today()+timedelta(days=14)
        while cls.day.weekday()>=5: cls.day+=timedelta(days=1)
        cls.typ=cls.env['hr.work.entry.type'].create({'name':'QA permission native','code':'QA_PERM_20','count_as':'absence',
            'requires_allocation':False,'leave_validation_type':'hr','time_off_selectable':True})
        cls.model=cls.env['hr.employee.permisos'].with_user(cls.manager).with_context(allowed_company_ids=[cls.a.id,cls.b.id])

    def test_guard_cron_and_no_legacy_creation(self):
        before=self.env['hr.leave.allocation'].search_count([])
        self.assertFalse(self.env.ref('permisos.vacionesporley').active)
        self.assertFalse(self.model.vacaciones_por_ley())
        self.assertEqual(self.env['hr.leave.allocation'].search_count([]),before)
        with self.assertRaises(UserError):
            self.model.create({'employe_id':self.own.id,'state':'aprobado'})
        self.assertEqual((self.own.permisos_dias,self.own.permisos_horas,self.own.permisos_minutos),(9,3,15))
        with self.assertRaises(UserError):
            self.own.with_user(self.manager).write({'permisos_dias':99})

    def test_native_request_preserves_balances(self):
        before=(self.own.permisos_dias,self.own.permisos_horas,self.own.permisos_minutos)
        model=self.env['hr.leave'].with_user(self.worker).with_context(allowed_company_ids=self.a.ids,
            tracking_disable=True,mail_create_nosubscribe=True)
        vals={'employee_id':self.own.id,'work_entry_type_id':self.typ.id,'request_date_from':self.day,'request_date_to':self.day,'name':'QA native permission'}
        leave=model.create(vals)
        self.assertEqual(leave.state,'confirm')
        self.assertEqual(leave.company_id,self.a)
        with self.assertRaises(AccessError),self.cr.savepoint():
            model.create(dict(vals,employee_id=self.peer.id))
        self.assertEqual((self.own.permisos_dias,self.own.permisos_horas,self.own.permisos_minutos),before)
        with self.assertRaises(UserError):
            self.env['report.permisos.report_hr_employee_permission']._get_report_values(leave.ids)

    def test_classified_history_only_own_and_current_company(self):
        # Only synthetic seed for archived legacy rows, never a real migration.
        ids=[]
        for name,employee,company in [('QA own',self.own,self.a),('QA peer',self.peer,self.a),('QA ambiguous',self.own,False),('QA foreign',self.own,self.b)]:
            self.env.cr.execute("""INSERT INTO hr_employee_permisos
                (name,employe_id,company_id,fecha_inicio,fecha_fin,cargo,reporto,state,dias,horas,minutos)
                VALUES (%s,%s,%s,now(),now(),'vaciones','anticipado','aprobado',1,2,3) RETURNING id""",
                (name,employee.id,company.id if company else None))
            ids.append(self.env.cr.fetchone()[0])
        self.assertEqual(set(self.model.search([('id','in',ids)]).ids),set(ids[:2]))
        own=self.model.with_user(self.worker).with_context(allowed_company_ids=self.a.ids)
        self.assertEqual(own.search([('id','in',ids)]).ids,ids[:1])
        with self.assertRaises(AccessError):
            own.browse(ids[1]).read(['dias'])
        with self.assertRaises(UserError):
            self.model.browse(ids[0]).aprobar()
