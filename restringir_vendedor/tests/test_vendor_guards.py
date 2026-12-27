from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase,new_test_user


@tagged('post_install','-at_install')
class TestSyntheticVendorGuards(TransactionCase):
    def test_vendor_cannot_create_products_or_delete_lead_even_when_acl_allows(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Vendor restriction tests require isolated synthetic lab')
        company=self.env.company
        user=new_test_user(self.env,login='synthetic_restricted_sales_manager',
            groups='sales_team.group_sale_manager,product.group_product_manager',
            company_id=company.id,company_ids=[Command.set(company.ids)])
        user.sudo().vendor=True
        lead=self.env['crm.lead'].create({'name':'Synthetic lead','company_id':company.id,'user_id':user.id})
        for model in ['product.product','product.template']:
            with self.assertRaises(UserError),self.cr.savepoint():
                self.env[model].with_user(user).create({'name':'Synthetic blocked product'})
        with self.assertRaises(UserError),self.cr.savepoint():
            lead.with_user(user).unlink()
        self.assertTrue(lead.exists())
        with self.assertRaises(AccessError),self.cr.savepoint():
            user.with_user(user).write({'vendor':False})
        self.assertTrue(user.sudo().vendor)
        user.sudo().vendor=False
        product=self.env['product.template'].with_user(user).create({'name':'Synthetic permitted product'})
        self.assertTrue(product.exists())
        lead.with_user(user).unlink()
        self.assertFalse(lead.exists())
