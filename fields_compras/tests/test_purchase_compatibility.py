from odoo import Command, fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestPurchaseCompatibility(TransactionCase):
    def test_location_default_uses_exact_existing_mapping(self):
        user = new_test_user(self.env, login='synthetic_payment_region',
            groups='account.group_account_user', company_id=self.env.company.id)
        for value, region in [('1','Nicaragua'), ('2','San Pedro Sula'), ('3','Tegucigalpa')]:
            user.sudo().ubicacion_vendedor = value
            self.assertEqual(self.env['account.payment'].with_user(user).default_get(['region'])['region'], region)
        user.sudo().ubicacion_vendedor = False
        # A user without a location cannot be arbitrarily assigned a region.
        self.assertFalse(self.env['account.payment'].with_user(user).default_get(['region']).get('region'))
