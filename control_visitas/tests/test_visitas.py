from io import BytesIO
from zipfile import ZipFile

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestSyntheticVisits(TransactionCase):
    def test_regions_counts_and_report_without_sending_mail(self):
        tgu = new_test_user(self.env, login='synthetic_visits_tgu', groups='base.group_user,control_visitas.visitas_manager')
        sps = new_test_user(self.env, login='synthetic_visits_sps', groups='base.group_user,control_visitas.visitas_manager')
        tgu.sudo().write({'ubicacion_vendedor': '3'})
        sps.sudo().write({'ubicacion_vendedor': '2'})
        Visit = self.env['control.visitas']
        first = Visit.with_user(tgu).create([{'name': 'Visita Tienda Megatk'} for _ in range(3)])
        second = Visit.with_user(sps).create({'name': 'Visita Tienda Megatk'})
        self.assertEqual(first.mapped('region'), ['TGU', 'TGU', 'TGU'])
        self.assertEqual(second.region, 'SPS')
        self.assertEqual(Visit.search_count([('id', 'in', (first | second).ids), ('region', '=', 'TGU')]), 3)
        self.assertEqual(Visit.search_count([('id', 'in', (first | second).ids), ('region', '=', 'SPS')]), 1)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            Visit.with_user(sps).create({'name': 'Visita Lenka'})
        html, _fmt = self.env['ir.actions.report']._render_qweb_html(
            'control_visitas.control_visitas_report_pdf_action', res_ids=(first | second).ids)
        text = html.decode() if isinstance(html, bytes) else str(html)
        self.assertIn('Visita Tienda Megatk', text)
        self.assertIn('TGU', text)
        self.assertIn('SPS', text)
        self.assertFalse(self.env.ref('control_visitas.visitas_diarias_send_email').active)
        report = self.env['registro.visitas'].create({
            'fecha_reporte': fields.Date.today(), 'fecha_final': fields.Date.today(),
            'visita_diaria': [Command.set((first | second).ids)],
        })
        action = report.exportar_excel()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        attachment = self.env['ir.attachment'].search([
            ('res_model', '=', report._name), ('res_id', '=', report.id),
        ], limit=1)
        self.assertTrue(attachment)
        self.assertFalse(attachment.public)
        with ZipFile(BytesIO(attachment.raw.content)) as workbook:
            self.assertIn('xl/worksheets/sheet1.xml', workbook.namelist())
            strings = workbook.read('xl/sharedStrings.xml').decode('utf-8')
            self.assertIn('TGU', strings)
            self.assertIn('SPS', strings)
        outsider = new_test_user(self.env, login='synthetic_visit_outsider', groups='base.group_user')
        with self.assertRaises(AccessError):
            attachment.with_user(outsider).read(['raw'])
