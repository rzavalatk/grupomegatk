from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestPartnerCompany(TransactionCase):
    def test_active_company_and_explicit_company(self):
        other = self.env['res.company'].create({'name': 'Empresa RTN prueba'})
        Partner = self.env['res.partner'].with_context(no_vat_validation=True)
        partner = Partner.with_company(other).create({'name': 'Cliente en activa'})
        self.assertEqual(partner.company_id, other)
        explicit = Partner.with_company(other).create({'name': 'Cliente explícito', 'company_id': self.env.company.id})
        self.assertEqual(explicit.company_id, self.env.company)

    def test_rtn_independent_per_company_and_duplicate_write(self):
        other = self.env['res.company'].create({'name': 'Otra empresa RTN prueba'})
        Partner = self.env['res.partner'].with_context(no_vat_validation=True)
        first = Partner.create({'name': 'Primero RTN', 'vat': 'RTN-PRUEBA-UNICO'})
        second = Partner.with_company(other).create({'name': 'Segundo RTN', 'vat': first.vat})
        self.assertNotEqual(first.company_id, second.company_id)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            Partner.create({'name': 'Duplicado RTN', 'vat': first.vat})
        third = Partner.create({'name': 'Otro RTN'})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            third.vat = first.vat
        with self.assertRaises(ValidationError), self.cr.savepoint():
            Partner.create([{'name': 'Lote uno', 'vat': 'RTN-LOTE'}, {'name': 'Lote dos', 'vat': 'RTN-LOTE'}])


    def test_income_line_labels_and_storage_remain_distinct(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            self.skipTest('Requires isolated Odoo 20 synthetic laboratory')
        names = ('x_ingresotk', 'x_ingresome', 'x_ingresonic')
        for model in ('product.template', 'product.product'):
            meta = self.env[model].with_context(lang='en_US').fields_get(list(names), ['string', 'selection'])
            self.assertEqual(len(set(meta[n]['string'] for n in names)), 3)
            self.assertIn('energia', dict(meta['x_ingresotk']['selection']))
            self.assertIn('odontologia', dict(meta['x_ingresome']['selection']))
            self.assertIn('energia', dict(meta['x_ingresonic']['selection']))
            self.assertIn('odontologia', dict(meta['x_ingresonic']['selection']))
        product = self.env['product.template'].create({
            'name': 'QA isolated income line labels',
            'company_id': self.env.company.id,
            'x_ingresotk': 'pos', 'x_ingresome': 'odontologia', 'x_ingresonic': 'seguridad',
        })
        self.assertEqual((product.x_ingresotk, product.x_ingresome, product.x_ingresonic),
                         ('pos', 'odontologia', 'seguridad'))
        self.assertEqual(product.product_variant_id.x_ingresome, 'odontologia')
