from datetime import date
from decimal import Decimal
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestParallelBCHCurrency(TransactionCase):
    """Synthetic companies and dates; no BCH API request or production data."""
    def test_same_date_uses_new_rate_and_is_idempotent(self):
        hnl = self.env.ref('base.HNL')
        usd = self.env.ref('base.USD')
        hnl.active = True
        usd.active = True
        companies = self.env['res.company'].create([
            {'name': 'BCH QA company %s' % i, 'currency_id': hnl.id}
            for i in range(3)
        ])
        Rate = self.env['res.currency.rate'].sudo()
        before = date(2026, 11, 11)
        today = date(2026, 11, 12)
        for company in companies:
            Rate.create({'name': before, 'currency_id': usd.id,
                         'company_id': company.id, 'rate': 1 / 24.0})
        service = self.env['megatk.bch.currency.service']
        # No requests, no actual company IDs, no real published rates.
        with patch.object(type(service), '_AUTHORIZED_COMPANY_IDS', tuple(companies.ids)), \
             patch.object(type(service), '_quote', return_value=(today, Decimal('25'))):
            preview, results = service.update_usd_rates()
            self.assertEqual(len(results), 3)
            self.assertAlmostEqual(preview['usd_per_hnl'], 0.04, places=10)
            service.update_usd_rates()
        for company in companies:
            records = Rate.search([('currency_id', '=', usd.id),
                ('company_id', '=', company.id), ('name', '=', today)])
            self.assertEqual(len(records), 1)
            self.assertAlmostEqual(records.rate, 0.04, places=10)
            self.assertAlmostEqual(usd.with_company(company)._convert(
                100.0, hnl, company, today), 2500.0, places=2)
