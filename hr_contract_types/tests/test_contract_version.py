from datetime import timedelta
from odoo import Command,fields
from odoo.exceptions import AccessError,UserError,ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase,new_test_user


@tagged('post_install','-at_install')
class TestSyntheticContractVersions(TransactionCase):
    def setUp(self):
        super().setUp()
        if not (self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-')
                or self.env.cr.dbname=='contract_version_synthetic_ci'):
            raise AssertionError('Contract metadata tests require isolated synthetic database')
        self.env.user.sudo().write({'group_ids':[Command.link(self.env.ref('hr.group_hr_manager').id)]})
        self.company=self.env.company
        self.start=fields.Date.today()-timedelta(days=30)
        self.day=fields.Date.today()
        self.kind=self.env.ref('hr_contract_types.hr_contract_type_ind')
        self.telework=self.env['telework.days'].create({'name':'Synthetic weekday'})
        self.employee=self.env['hr.employee'].create({
            'name':'Synthetic contract employee','company_id':self.company.id,
            'date_version':self.start,'contract_date_start':self.start,'wage':1000,
            'type_id':self.kind.id,'salary_type':'mensual','pay_type':'transferencia',
            'bank':'Synthetic bank','account_number':'QA-0000','account_type':'ahorro',
            'health':True,'social_security':True,'social_security_pay':10,
            'telework_modality':True,'telework_days':[Command.set(self.telework.ids)],
        })

    def test_effective_version_preserves_previous_wage_and_metadata(self):
        earlier=self.employee._get_version(self.start)
        later=self.employee.create_version({'date_version':self.day,'wage':1200,'salary_type':'quincenal'})
        self.assertNotEqual(earlier,later)
        self.assertEqual(earlier.wage,1000)
        self.assertEqual(later.wage,1200)
        self.assertEqual(earlier.salary_type,'mensual')
        self.assertEqual(later.salary_type,'quincenal')
        self.assertEqual(earlier.date_end,self.day-timedelta(days=1))
        self.assertEqual(later.contract_date_start,self.start)
        self.assertEqual(later.type_id,self.kind)
        self.assertEqual(later.telework_days,self.telework)
        self.assertEqual(later.account_number,'QA-0000')
        self.assertEqual(self.employee._get_version(self.day),later)

    def test_telework_and_deduction_rules(self):
        version=self.employee._get_version(self.start)
        with self.assertRaises(ValidationError),self.cr.savepoint():
            version.write({'telework_days':[Command.clear()]})
        self.assertEqual(version.telework_days,self.telework)
        version.validate_deductions()
        version.write({'loans':True,'loans_pay':0})
        with self.assertRaises(UserError):
            version.validate_deductions()

    def test_bank_data_not_visible_to_hr_officer(self):
        officer=new_test_user(self.env,login='synthetic_hr_officer_without_salary_access',
            groups='hr.group_hr_user',company_id=self.company.id,company_ids=[Command.set(self.company.ids)])
        version=self.employee._get_version(self.start)
        self.assertFalse(officer.has_group('hr.group_hr_manager'))
        with self.assertRaises(AccessError),self.cr.savepoint():
            version.with_user(officer).read(['account_number'])
