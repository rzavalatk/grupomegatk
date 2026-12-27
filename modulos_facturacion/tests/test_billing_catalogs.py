from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase,new_test_user


@tagged('post_install','-at_install')
class TestSyntheticBillingCatalogs(TransactionCase):
    def test_catalog_groups_and_company_scope(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Catalog tests require isolated synthetic lab')
        company=self.env.company
        other=self.env['res.company'].create({'name':'Synthetic other billing company','currency_id':company.currency_id.id})
        user=new_test_user(self.env,login='synthetic_billing_catalog_manager',
            groups='modulos_facturacion.departamento_manager,modulos_facturacion.ciudad_manager,modulos_facturacion.type_company_manager',
            company_id=company.id,company_ids=[Command.set(company.ids)])
        staff=new_test_user(self.env,login='synthetic_billing_catalog_staff',groups='base.group_user',
            company_id=company.id,company_ids=[Command.set(company.ids)])
        dept=self.env['departamentos.departamentos'].with_user(user).create({'name':'Synthetic department','codigo_postal':'QA001'})
        city=self.env['departamentos.ciudad'].with_user(user).create({'name':'Synthetic city','departamento':dept.id})
        self.assertEqual(dept.ciudades,city)
        model=self.env['type.partner.company']
        own=model.with_user(user).create({'name':'Synthetic business type','compañia':company.id})
        foreign=model.sudo().with_company(other).create({'name':'Synthetic foreign type','compañia':other.id})
        self.assertIn(own,model.with_user(user).search([('id','in',(own|foreign).ids)]))
        self.assertNotIn(foreign,model.with_user(user).search([('id','in',(own|foreign).ids)]))
        with self.assertRaises(AccessError),self.cr.savepoint():
            foreign.with_user(user).read(['name'])
        with self.assertRaises(AccessError),self.cr.savepoint():
            model.with_user(staff).create({'name':'Prohibited','compañia':company.id})
