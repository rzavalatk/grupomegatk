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
        unrelated = self.env['res.company'].create({
            'name': 'BCH QA unrelated company', 'currency_id': hnl.id,
        })
        Rate.create([
            {'name': before, 'currency_id': usd.id, 'company_id': unrelated.id, 'rate': 0.04},
            {'name': today, 'currency_id': usd.id, 'company_id': unrelated.id, 'rate': 0.05},
        ])
        eur = self.env.ref('base.EUR')
        eur.active = True
        for company in companies:
            Rate.create([
                {'name': before, 'currency_id': eur.id, 'company_id': company.id, 'rate': 0.1},
                {'name': today, 'currency_id': eur.id, 'company_id': company.id, 'rate': 0.05},
            ])
        service = self.env['megatk.bch.currency.service']
        # No requests, no actual company IDs, no real published rates.
        with patch.object(type(service), '_AUTHORIZED_COMPANY_IDS', tuple(companies.ids)), \
             patch.object(type(service), '_quote', return_value=(today, Decimal('25'))):
            # Prime the native cache with the old rate before applying today's BCH quote.
            for company in companies:
                self.assertAlmostEqual(usd.with_company(company)._convert(
                    100.0, hnl, company, today), 2400.0, places=2)
            preview, results = service.update_usd_rates()
            self.assertEqual(len(results), 3)
            self.assertAlmostEqual(preview['usd_per_hnl'], 0.04, places=10)
            service.update_usd_rates()
            for company in companies:
                records = Rate.search([('currency_id', '=', usd.id),
                    ('company_id', '=', company.id), ('name', '=', today)])
                self.assertEqual(len(records), 1)
                self.assertAlmostEqual(records.rate, 0.04, places=10)
                self.assertTrue(records.bch_published_rate)
                self.assertAlmostEqual(usd.with_company(company)._convert(
                    100.0, hnl, company, today), 2500.0, places=2)
                prior = Rate.search([('currency_id', '=', usd.id),
                    ('company_id', '=', company.id), ('name', '=', before)])
                self.assertAlmostEqual(prior.rate, 1 / 24.0, places=10)
                self.assertFalse(prior.bch_published_rate)
                self.assertAlmostEqual(eur.with_company(company)._convert(
                    100.0, hnl, company, today), 1000.0, places=2)
            self.assertAlmostEqual(usd.with_company(unrelated)._convert(
                100.0, hnl, unrelated, today), 2500.0, places=2)
            self.assertFalse(Rate.search([('currency_id', '=', usd.id),
                ('company_id', '=', unrelated.id), ('name', '=', today)]).bch_published_rate)
