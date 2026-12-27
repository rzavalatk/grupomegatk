from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install','-at_install')
class TestSyntheticWorkOrder(TransactionCase):
    def test_work_order_prints_original_product_units_and_flags(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Work order tests require isolated synthetic database')
        company=self.env.company
        customer=self.env['res.partner'].create({'name':'Synthetic work order client'})
        product=self.env['product.product'].create({'name':'Synthetic print job'})
        order=self.env['sale.order'].create({'partner_id':customer.id,'company_id':company.id,
            'ot_arte':True,'ot_instalacion':True,'ot_observaciones':'QA-WORK-ORDER-NOTE',
            'order_line':[Command.create({'product_id':product.id,'product_uom_qty':2,'price_unit':50,
                'x_series':'QA-WORK-ORDER-SERIAL'})]})
        self.assertIn('Synthetic print job', order.order_line.label)
        self.assertEqual(order.order_line.x_series, 'QA-WORK-ORDER-SERIAL')
        self.assertEqual(order.ot_observaciones, 'QA-WORK-ORDER-NOTE')
        self.assertTrue(order.ot_arte)
        self.assertFalse(order.ot_ojetes)
        self.assertEqual(order.order_line.product_uom_qty,2)
        html,_=self.env['ir.actions.report']._render_qweb_html('orden_trabajo.sale_orden_ot',order.ids)
        html=html.decode() if isinstance(html,bytes) else str(html)
        for value in ('Synthetic print job','Synthetic work order client','QA-WORK-ORDER-NOTE','QA-WORK-ORDER-SERIAL','ORDEN DE TRABAJO'):
            self.assertIn(value,html)
