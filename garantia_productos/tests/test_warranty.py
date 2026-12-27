from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSyntheticWarranty(TransactionCase):
    def test_completed_delivery_only_shows_serial_and_warranty(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Warranty tests require isolated synthetic database')
        company=self.env.company
        warehouse=self.env['stock.warehouse'].search([('company_id','=',company.id)],limit=1)
        source=warehouse.lot_stock_id
        destination=self.env.ref('stock.stock_location_customers')
        customer=self.env['res.partner'].create({'name':'Synthetic warranty client'})
        product=self.env['product.product'].create({'name':'Synthetic warranty equipment','type':'consu','is_storable':True,'barcode':'QA-WARRANTY-001'})
        sale=self.env['sale.order'].create({'partner_id':customer.id,'company_id':company.id,'warehouse_id':warehouse.id,
            'order_line':[Command.create({'product_id':product.id,'product_uom_qty':1,'price_unit':100,'x_series':'QA-SERIAL-001'})]})
        self.env['stock.quant']._update_available_quantity(product,source,1)
        picking=self.env['stock.picking'].create({'partner_id':customer.id,'company_id':company.id,'picking_type_id':warehouse.out_type_id.id,
            'location_id':source.id,'location_dest_id':destination.id,'origin':'QA-WARRANTY-ORDER'})
        move=self.env['stock.move'].create({'product_id':product.id,'product_uom_qty':1,'uom_id':product.uom_id.id,
            'picking_id':picking.id,'sale_line_id':sale.order_line.id,'location_id':source.id,'location_dest_id':destination.id,
            'x_period':'QA-12-MONTHS'})
        with self.assertRaises(UserError),self.cr.savepoint():
            picking.letter_of_warranty()
        picking.action_confirm()
        picking.action_assign()
        move.write({'quantity':1,'picked':True})
        picking.button_validate()
        self.assertEqual(picking.state,'done')
        self.assertEqual(picking.letter_of_warranty()['type'],'ir.actions.report')
        html,_=self.env['ir.actions.report']._render_qweb_html('garantia_productos.stock_picking_letter_warrenty_custom',picking.ids)
        text=html.decode() if isinstance(html,bytes) else str(html)
        for content in ('Synthetic warranty client','Synthetic warranty equipment','QA-SERIAL-001','QA-12-MONTHS','QA-WARRANTY-ORDER'):
            self.assertIn(content,text)
