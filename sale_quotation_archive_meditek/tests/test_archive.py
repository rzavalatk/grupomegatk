import re

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestQuotationArchive(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Reserve the actual scope IDs only in an explicitly disposable test DB.
        # Earlier test savepoints roll back records, not PostgreSQL sequences.
        dbname = cls.env.cr.dbname
        if not (dbname == 'archive_synthetic_ci' or re.fullmatch(
                r'grupomegatk-codex-odoo20-parallel-20261224-\d+', dbname)):
            raise AssertionError('Archive fixture requires the explicitly isolated synthetic test database')
        companies = cls.env['res.company'].sudo()
        cr = cls.env.cr
        cr.execute("SELECT pg_get_serial_sequence('res_company', 'id')")
        if cr.fetchone()[0] != 'public.res_company_id_seq':
            raise AssertionError('Unexpected company sequence in synthetic database')
        cr.execute('SELECT last_value FROM res_company_id_seq')
        original_sequence = cr.fetchone()[0]
        try:
            for company_id in (8, 9):
                if companies.browse(company_id).exists():
                    continue
                with cr.savepoint():
                    cr.execute("SELECT setval('res_company_id_seq', %s, false)", (company_id,))
                    company = companies.create({
                        'name': 'Synthetic archive company %s' % company_id,
                        'country_id': cls.env.company.country_id.id,
                        'currency_id': cls.env.company.currency_id.id,
                    })
                    if company.id != company_id:
                        raise AssertionError('Synthetic company ID reservation failed')
        finally:
            cr.execute("SELECT setval('res_company_id_seq', GREATEST(%s, "
                       "(SELECT last_value FROM res_company_id_seq), "
                       "(SELECT COALESCE(MAX(id), 1) FROM res_company)), true)", (original_sequence,))
        cls.company8, cls.company9 = cls.env['res.company'].browse([8, 9])
        cls.reader = new_test_user(cls.env, login='synthetic_archive_operator',
            groups='sales_team.group_sale_manager,sale_quotation_archive_meditek.group_quotation_archiver',
            company_id=9, company_ids=[Command.set([8, 9])])
        cls.other = new_test_user(cls.env, login='synthetic_without_archive_role',
            groups='sales_team.group_sale_manager', company_id=9,
            company_ids=[Command.set([9])])
        cls.partner = cls.env['res.partner'].with_company(cls.company9).create({
            'name': 'Synthetic archive customer 9', 'company_id': 9,
        })
        cls.partner8 = cls.env['res.partner'].with_company(cls.company8).create({
            'name': 'Synthetic archive customer 8', 'company_id': 8,
        })

    def quote(self, company=None):
        company = company or self.company9
        partner = self.partner8 if company == self.company8 else self.partner
        return self.env['sale.order'].with_company(company).create({
            'partner_id': partner.id, 'company_id': company.id,
        })

    def as_reader(self, orders):
        return orders.with_user(self.reader).with_context(allowed_company_ids=[8, 9])

    def test_archive_restore_and_native_search(self):
        order = self.quote()
        operator = self.as_reader(order)
        self.assertTrue(operator.action_archive())
        self.assertFalse(order.active)
        self.assertEqual(order.state, 'draft')
        self.assertEqual(order.quotation_archive_uid, self.reader)
        stamp = order.quotation_archive_date
        self.assertTrue(stamp)
        self.assertFalse(operator.search([('id', '=', order.id)]))
        self.assertTrue(operator.with_context(active_test=False).search([('id', '=', order.id)]))
        self.assertTrue(operator.action_archive())  # Idempotent retry retains author/date.
        self.assertEqual(order.quotation_archive_date, stamp)
        operator.action_unarchive()
        self.assertTrue(order.active)
        self.assertEqual(order.state, 'draft')
        self.assertEqual(order.quotation_archive_date, stamp)

    def test_sent_quotation_allowed(self):
        order = self.quote()
        order.write({'state': 'sent'})
        self.as_reader(order).action_archive()
        self.assertFalse(order.active)
        self.assertEqual(order.state, 'sent')

    def test_existing_sales_manager_does_not_get_archive_implicitly(self):
        order = self.quote().with_user(self.other)
        with self.assertRaises(AccessError):
            order.action_archive()

    def test_other_company_and_mixed_batch_blocked(self):
        order9, order8 = self.quote(), self.quote(self.company8)
        with self.assertRaises(AccessError):
            self.as_reader(order9 | order8).action_archive()
        self.assertTrue(order9.active)
        self.assertTrue(order8.active)

    def test_confirmed_and_cancelled_orders_blocked(self):
        for state in ('sale', 'cancel'):
            order = self.quote()
            order.write({'state': state})
            with self.assertRaises(UserError):
                self.as_reader(order).action_archive()
            self.assertTrue(order.active)

    def test_no_business_changes_in_archive_call_or_while_archived(self):
        order = self.quote()
        operator = self.as_reader(order)
        with self.assertRaises(UserError):
            operator.write({'active': False, 'note': 'forbidden combined edit'})
        operator.action_archive()
        for values in ({'state': 'sale'}, {'note': 'forbidden'}, {'active': 0}):
            with self.assertRaises(UserError):
                operator.write(values)
        with self.assertRaises(UserError):
            operator.unlink()

    def test_no_forged_metadata_or_hidden_creation(self):
        operator = self.as_reader(self.quote())
        with self.assertRaises(AccessError):
            operator.write({'quotation_archive_uid': self.other.id})
        with self.assertRaises(AccessError):
            operator.create({'partner_id': self.partner.id, 'active': False})

    def test_no_superuser_bypass(self):
        with self.assertRaises(AccessError):
            self.as_reader(self.quote()).sudo().action_archive()

    def test_rpc_context_cannot_create_hidden_or_forged_history(self):
        order = self.env['sale.order'].with_company(self.company9).with_context(
            default_active=False, default_quotation_archive_uid=self.reader.id,
            default_quotation_archive_date='2020-01-01 00:00:00',
        ).create({'partner_id': self.partner.id})
        self.assertTrue(order.active)
        self.assertFalse(order.quotation_archive_uid)
        self.assertFalse(order.quotation_archive_date)
