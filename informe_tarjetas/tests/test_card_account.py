from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install','-at_install')
class TestSyntheticCardAccount(TransactionCase):
    def test_card_flag_does_not_change_native_account_type(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Tests require the isolated synthetic Odoo 20 lab')
        company=self.env.company
        accounts=self.env['account.account'].create([
            {'name':'Synthetic flagged card','code':'LABCARD01','account_type':'liability_credit_card',
             'company_ids':[Command.set(company.ids)],'is_target':True},
            {'name':'Synthetic ordinary card','code':'LABCARD02','account_type':'liability_credit_card',
             'company_ids':[Command.set(company.ids)]},
        ])
        self.assertEqual(accounts.mapped('is_target'),[True,False])
        self.assertEqual(accounts.mapped('account_type'),['liability_credit_card','liability_credit_card'])
        self.assertEqual(self.env['account.account'].search([('id','in',accounts.ids),('is_target','=',True)]),accounts[0])
