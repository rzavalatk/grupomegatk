from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged


@tagged('post_install','-at_install')
class TestSyntheticAssetMetadata(AccountTestInvoicingCommon):
    def test_asset_metadata_and_employee_company(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Tests require the isolated synthetic Odoo 20 lab')
        company=self.env.company
        self.env.user.sudo().write({'group_ids':[Command.link(self.env.ref('hr.group_hr_manager').id)]})
        department=self.env['hr.department'].create({'name':'Synthetic asset department','company_id':company.id})
        employee=self.env['hr.employee'].create({'name':'Synthetic asset keeper','company_id':company.id,
                                                 'department_id':department.id})
        accounts=self.env['account.account'].create([
            {'name':'Synthetic fixed asset','code':'LABFIX01','account_type':'asset_fixed','company_ids':[Command.set(company.ids)]},
            {'name':'Synthetic accumulated depreciation','code':'LABFIX02','account_type':'asset_fixed','company_ids':[Command.set(company.ids)]},
            {'name':'Synthetic depreciation expense','code':'LABFIX03','account_type':'expense_depreciation','company_ids':[Command.set(company.ids)]},
        ])
        journal=self.env['account.journal'].create({'name':'Synthetic asset journal','code':'LFIX','type':'general','company_id':company.id})
        asset=self.env['account.asset'].create({'name':'Synthetic fixed asset','company_id':company.id,
            'original_value':1000,'acquisition_date':fields.Date.today(),'method':'linear','method_number':5,
            'method_period':'12','account_asset_id':accounts[0].id,'account_depreciation_id':accounts[1].id,
            'account_depreciation_expense_id':accounts[2].id,'journal_id':journal.id,
            'employee_id':employee.id,'marca':'Synthetic brand','modelo':'Synthetic model','serie':'LAB-SERIAL'})
        self.assertEqual(asset.employee_id,employee)
        self.assertEqual(asset.departamento,department.name)
        self.assertEqual(asset.serie,'LAB-SERIAL')
        self.assertAlmostEqual(asset.original_value,1000)
        other=self.env['res.company'].create({'name':'Synthetic other asset company'})
        foreign=self.env['hr.employee'].sudo().with_company(other).create({'name':'Synthetic foreign keeper','company_id':other.id})
        with self.assertRaises((AccessError,UserError,ValidationError)),self.cr.savepoint():
            asset.write({'employee_id':foreign.id})
        self.assertEqual(asset.employee_id,employee)
