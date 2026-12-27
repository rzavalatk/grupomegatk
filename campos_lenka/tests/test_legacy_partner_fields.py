from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install','-at_install')
class TestSyntheticLegacyLenkaPartner(TransactionCase):
    def test_legacy_partner_finance_fields_can_round_trip(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Legacy partner financial metadata tests require isolated synthetic lab')
        partner=self.env['res.partner'].create({'name':'Synthetic legacy finance partner','cedula':'QA-NOT-A-REAL-ID','int_corrint':4.5})
        self.assertEqual(partner.cedula,'QA-NOT-A-REAL-ID')
        self.assertEqual(partner.int_morat,2)
        self.assertEqual(partner.int_corrint,4.5)
        partner.write({'int_morat':3})
        self.assertEqual(partner.int_morat,3)
