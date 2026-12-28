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
        # Verify the bound report action and its native HTML/test-PDF route.
        # Real PDF rendering is not forced here: Odoo's test workers may not
        # be able to service the renderer's asset requests. No send/print hook.
        actions = {
            'ingreso_print_view': 'fields_megatk.crm_orden_ingreso',
            'visita_print_view': 'fields_megatk.crm_visita_tecnica',
            'entrega_equipo_print_view': 'fields_megatk.crm_entrega_equipo',
        }
        leads = lead.ids + no_accessory.ids
        related = [('res_model', '=', 'crm.lead'), ('res_id', 'in', leads)]
        messages = [('model', '=', 'crm.lead'), ('res_id', 'in', leads)]
        attachment_count = self.env['ir.attachment'].search_count(related)
        message_count = self.env['mail.message'].search_count(messages)
        other_manager = new_test_user(
            self.env, login='qa_crm_technical_report_company_a',
            groups='sales_team.group_sale_manager',
            company_id=a.id, company_ids=[Command.set(a.ids)],
        )
        hidden = lead.with_user(other_manager).with_context(allowed_company_ids=[a.id])
        with self.assertRaises(AccessError):
            hidden.check_access('read')
        own_partner = self.env['res.partner'].with_company(a).create({
            'name': 'SYNTHETIC-CRM-CUSTOMER-A', 'company_id': a.id,
            'email': 'crm-customer-a@example.invalid', 'lang': 'en_US',
        })
        own = self.env['crm.lead'].with_company(a).with_context(
            tracking_disable=True, mail_create_nosubscribe=True,
        ).create({'name': 'SYNTHETIC-CRM-REPORT-A', 'company_id': a.id,
                  'partner_id': own_partner.id, 'user_id': other_manager.id,
                  'serie': 'SYNTHETIC-CRM-SERIAL-A'})
        own = own.with_user(other_manager).with_context(allowed_company_ids=[a.id])
        own.check_access('read')
        # Internal template rendering only; never call imprimir_soporte or send mail.
        for name in ('ingreso_print_view', 'visita_print_view', 'entrega_equipo_print_view'):
            with self.subTest(report=name):
                output = lead.env['ir.actions.report']._render_template('fields_megatk.' + name, {
                    'docs': lead, 'doc_ids': lead.ids, 'doc_model': 'crm.lead',
                }).decode()
                document = html.fromstring(output)
                body = document.text_content()
                report = self.env.ref(actions[name])
                self.assertEqual(report.model, 'crm.lead')
                self.assertEqual(report.binding_model_id.model, 'crm.lead')
                self.assertEqual(report.report_type, 'qweb-pdf')
                self.assertEqual(report.report_name, 'fields_megatk.' + name)
                self.assertEqual(report.paperformat_id,
                                 self.env.ref('formatos_papel_mega.report_paperformat_8_0f21f71b'))
                report_service = lead.env['ir.actions.report'].with_context(
                    force_report_rendering=False, report_pdf_no_attachment=True,
                )
                actual, kind = report_service._render_qweb_html(actions[name], lead.ids)
                self.assertEqual(kind, 'html')
                actual_body = html.fromstring(actual).text_content()
                self.assertIn('SYNTHETIC-CRM-CUSTOMER-B', actual_body)
                self.assertIn('SYNTHETIC-CRM-B-FOOTER', actual_body)
                self.assertNotIn('SYNTHETIC-CRM-A-FOOTER', actual_body)
                pdf_fallback, pdf_kind = report_service._render_qweb_pdf(actions[name], lead.ids)
                self.assertEqual(pdf_kind, 'html', 'Odoo test fallback does not prove binary PDF')
                self.assertIn('SYNTHETIC-CRM-CUSTOMER-B', html.fromstring(pdf_fallback).text_content())
                # Verify a crafted report request cannot read another company's
                # record even though this manager has catalog read permission.
                hidden_service = hidden.env['ir.actions.report']
                with self.assertRaises(AccessError):
                    hidden_service._render_qweb_html(actions[name], hidden.ids)
                with self.assertRaises(AccessError):
                    hidden_service._render_qweb_html(report.report_name, hidden.ids)
                with self.assertRaises(AccessError):
                    hidden_service._render_qweb_pdf(report.id, res_ids=hidden.id)
                # Guard before launching the binary renderer, even if explicitly
                # requested: forbidden records must not reach the PDF engine.
                with self.assertRaises(AccessError):
                    hidden_service.with_context(force_report_rendering=True)._render_qweb_pdf(
                        actions[name], res_ids=hidden.ids,
                    )
                with self.assertRaises(AccessError):
                    hidden_service._render_qweb_text(actions[name], hidden.ids)
                with self.assertRaises(AccessError):
                    hidden_service._render_qweb_html(actions[name], own.ids + hidden.ids)
                own_output, own_kind = own.env['ir.actions.report']._render_qweb_html(
                    actions[name], own.ids,
                )
                self.assertEqual(own_kind, 'html')
                own_body = html.fromstring(own_output).text_content()
                self.assertIn('SYNTHETIC-CRM-CUSTOMER-A', own_body)
                self.assertNotIn('SYNTHETIC-CRM-CUSTOMER-B', own_body)
                self.assertIn('SYNTHETIC-CRM-A-FOOTER', own_body)
                self.assertNotIn('SYNTHETIC-CRM-B-FOOTER', own_body)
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

        self.assertEqual(self.env['ir.attachment'].search_count(related), attachment_count)
        self.assertEqual(self.env['mail.message'].search_count(messages), message_count)
