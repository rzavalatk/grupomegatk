from lxml import html

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install', '-at_install')
class TestCrmTechnicalReports20(TransactionCase):
    def test_legacy_crm_reports_company_and_visible_content(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        a = self.env.company
        b = self.env['res.company'].create({
            'name': 'QA CRM company B',
            'street': 'SYNTHETIC-CRM-B-FOOTER',
            'phone': '555-0128',
            'email': 'support-b@example.invalid',
        })
        a.write({'street': 'SYNTHETIC-CRM-A-FOOTER', 'email': 'support-a@example.invalid'})
        manager = new_test_user(
            self.env, login='qa_crm_technical_report_manager',
            groups='sales_team.group_sale_manager',
            company_id=a.id, company_ids=[Command.set((a | b).ids)],
        )
        partner = self.env['res.partner'].with_company(b).create({
            'name': 'SYNTHETIC-CRM-CUSTOMER-B', 'company_id': b.id,
            'phone': '555-0167', 'email': 'crm-customer@example.invalid',
            'lang': 'en_US',
        })
        brand = self.env['crm.lead.marca'].create({'name': 'SYNTHETIC-CRM-BRAND'})
        category = self.env['crm.lead.categoria'].create({
            'name': 'SYNTHETIC-CRM-CATEGORY', 'marca_id': brand.id,
        })
        model = self.env['crm.lead.modelo'].create({
            'name': 'SYNTHETIC-CRM-MODEL', 'categoria_id': category.id,
        })
        accessory = self.env['crm.lead.accesorios'].create({'name': 'SYNTHETIC-CRM-ACCESSORY'})
        lead = self.env['crm.lead'].with_company(b).with_context(
            tracking_disable=True, mail_create_nosubscribe=True,
        ).create({
            'name': 'SYNTHETIC-CRM-REPORT', 'company_id': b.id, 'partner_id': partner.id,
            'user_id': manager.id, 'phone': '555-0167', 'email_from': 'crm-customer@example.invalid',
            'serie': 'SYNTHETIC-CRM-SERIAL <literal>', 'marca_id': brand.id,
            'categoria_id': category.id, 'modelo_id': model.id,
            'accesorio_ids': [Command.link(accessory.id)],
            'fallas': 'SYNTHETIC-CRM-FAILURE', 'informe_tecnico': 'SYNTHETIC-CRM-DIAGNOSIS',
            'repor_tel': '555-0167', 'reporto': 'SYNTHETIC-CRM-REPORTER',
            'repor_direction': 'SYNTHETIC-CRM-VISIT-ADDRESS',
            'proposito': 'SYNTHETIC-CRM-PURPOSE', 'tipo_visita': 'garantia',
            'observacion_visita': '<p><strong>SYNTHETIC-CRM-OBSERVATION</strong></p>',
        })
        lead.invalidate_recordset(['accesorio_ids'])
        self.assertIn(accessory, lead.accesorio_ids, 'Synthetic link must be persisted before access checks')
        # The four catalog models are technical label lookups, not product or
        # partner master data. Read-only access for this tested manager role.
        catalogue = (brand, category, model, accessory)
        salesman = new_test_user(
            self.env, login='qa_crm_technical_report_other',
            groups='sales_team.group_sale_salesman',
            company_id=b.id, company_ids=[Command.set(b.ids)],
        )
        for record in catalogue:
            record.invalidate_recordset()
            allowed = record.with_user(manager)
            allowed.check_access('read')
            self.assertTrue(allowed.name.startswith('SYNTHETIC-CRM-'))
            for operation in ('write', 'create', 'unlink'):
                with self.assertRaises(AccessError):
                    allowed.check_access(operation)
            with self.assertRaises(AccessError):
                record.with_user(salesman).check_access('read')
        lead = lead.with_user(manager).with_context(allowed_company_ids=[b.id, a.id])
        self.assertEqual(lead.env.user.company_id, a)
        self.assertEqual(lead.env.company, b)
        lead.check_access('read')
        self.assertIn(accessory.id, lead.accesorio_ids.ids, 'Manager must see linked technical accessory')
        # Unlinked catalog records must not appear merely because the user can read them.
        another = self.env['crm.lead.accesorios'].create({'name': 'SYNTHETIC-UNLINKED-ACCESSORY'})
        no_accessory = self.env['crm.lead'].with_company(b).with_context(
            tracking_disable=True, mail_create_nosubscribe=True,
        ).create({'name': 'SYNTHETIC-NO-ACCESSORY', 'company_id': b.id, 'partner_id': partner.id,
                  'user_id': manager.id, 'serie': 'SYNTHETIC-EMPTY-SERIAL'})
        no_accessory = no_accessory.with_user(manager).with_context(allowed_company_ids=[b.id, a.id])
        no_accessory.check_access('read')
        self.assertFalse(no_accessory.accesorio_ids)
        self.assertNotIn(another.id, lead.accesorio_ids.ids)
        # Internal template rendering only; never call imprimir_soporte or send mail.
        for name in ('ingreso_print_view', 'visita_print_view', 'entrega_equipo_print_view'):
            with self.subTest(report=name):
                output = lead.env['ir.actions.report']._render_template('fields_megatk.' + name, {
                    'docs': lead, 'doc_ids': lead.ids, 'doc_model': 'crm.lead',
                }).decode()
                document = html.fromstring(output)
                body = document.text_content()
                self.assertIn('SYNTHETIC-CRM-B-FOOTER', body)
                self.assertNotIn('SYNTHETIC-CRM-A-FOOTER', body)
                self.assertIn('support-b@example.invalid', body)
                self.assertNotIn('support-a@example.invalid', body)
                self.assertNotIn('info@megatk.com', body)
                self.assertIn('SYNTHETIC-CRM-CUSTOMER-B', body)
                self.assertIn('555-0167', body)
                if name == 'visita_print_view':
                    self.assertIn('SYNTHETIC-CRM-PURPOSE', body)
                    self.assertIn('SYNTHETIC-CRM-VISIT-ADDRESS', body)
                    self.assertIn('SYNTHETIC-CRM-OBSERVATION', body)
                    self.assertTrue(document.xpath('//strong[contains(text(), "SYNTHETIC-CRM-OBSERVATION")]'))
                else:
                    self.assertIn('SYNTHETIC-CRM-SERIAL <literal>', body)
                    self.assertFalse(document.xpath('//literal'))
                    self.assertNotIn('SYNTHETIC-UNLINKED-ACCESSORY', body)
                    self.assertNotIn('(Ninguno)', body)
                    for value in ('BRAND', 'CATEGORY', 'MODEL', 'ACCESSORY', 'FAILURE'):
                        self.assertIn('SYNTHETIC-CRM-' + value, body)
                    if name == 'entrega_equipo_print_view':
                        self.assertIn('SYNTHETIC-CRM-DIAGNOSIS', body)

        for name in ('ingreso_print_view', 'entrega_equipo_print_view'):
            with self.subTest(empty_report=name):
                output = no_accessory.env['ir.actions.report']._render_template(
                    'fields_megatk.' + name, {'docs': no_accessory, 'doc_ids': no_accessory.ids,
                                              'doc_model': 'crm.lead'},
                ).decode()
                body = html.fromstring(output).text_content()
                self.assertIn('SYNTHETIC-EMPTY-SERIAL', body)
                self.assertIn('(Ninguno)', body)
                self.assertNotIn('SYNTHETIC-CRM-ACCESSORY', body)
                self.assertNotIn('SYNTHETIC-UNLINKED-ACCESSORY', body)
