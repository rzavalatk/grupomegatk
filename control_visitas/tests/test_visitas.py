from odoo.exceptions import ValidationError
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
