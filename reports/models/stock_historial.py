from itertools import groupby

from odoo import models, fields, api, Command, _
from odoo.exceptions import AccessError, ValidationError
from datetime import datetime, date
import time
from collections import defaultdict
import base64
import io
from odoo.tools.misc import xlsxwriter

import logging

_logger = logging.getLogger(__name__)


class StockReportHistory(models.Model):
    _name = 'stock.report.history'
    _description = 'Stock Report History'

    @api.onchange('date_from','date_to','company_id')
    def _onchange_date_from(self):
        self.name = "No vendido del " +str(self.date_from) + " al " + str(self.date_to)
    
    name = fields.Char(string="Nombre de reporte", required=True)
    date_from = fields.Datetime(string="Fecha inicio", required=True)
    date_to = fields.Datetime(string="Fecha final", required=True)
    company_id = fields.Many2one('res.company', string='Compañia', default=lambda self: self.env.company.id, required=True, readonly=True)

    state = fields.Selection([
        ('borrador', 'Borrador'),
        ('aprobado', 'Aprobado'),
        ('rechazado', 'Rechazado'),
        ], default='borrador')

    generation_log = fields.Text(string='Registro de generación', readonly=True)
    

    report_lines_from = fields.One2many(
        'stock.report.line', 'report_id_from', string="Report Lines From", readonly=True)
    report_lines_to = fields.One2many(
        'stock.report.line', 'report_id_to', string="Report Lines To", readonly=True)
    report_differences = fields.One2many(
        'stock.report.difference', 'report_id', string="Report Differences", readonly=True)
    
    location_ids = fields.Many2many('stock.location', string='Ubicaciones del reporte',
                                    domain="[('company_id', '=', company_id), ('usage', '=', 'internal')]")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('company_id', self.env.company.id) != self.env.company.id:
                raise AccessError(_('El reporte debe pertenecer a la empresa actual.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'company_id' in vals and any(r.company_id.id != vals['company_id'] for r in self):
            raise AccessError(_('No se puede reasignar la empresa del reporte.'))
        return super().write(vals)

    def _scope_locations(self):
        self.ensure_one()
        self.check_access('read')
        if self.company_id != self.env.company:
            raise AccessError(_('Seleccione la empresa del reporte.'))
        locations = self.location_ids
        if not locations:
            # Preserve known legacy mapping only if every original record still
            # resolves to the expected company's internal location.
            legacy = {8: [155, 161], 9: [181, 169, 175]}.get(self.company_id.id, [])
            locations = self.env['stock.location'].search([('id','in',legacy),
                ('company_id','=',self.company_id.id), ('usage','=','internal')])
            if len(locations) != len(legacy):
                locations = self.env['stock.location']
        if not locations or any(l.company_id != self.company_id or l.usage != 'internal' for l in locations):
            raise ValidationError(_('Seleccione las ubicaciones internas de la empresa antes de generar.'))
        locations.check_access('read')
        return locations

    def _snapshot(self, cutoff, locations):
        self.ensure_one()
        products = self.env['product.product'].with_company(self.company_id).search([
            ('company_id','=',self.company_id.id), ('active','=',True),
            ('is_storable','=',True), ('list_price','>',0)])
        product_ids = products.ids
        quantities = defaultdict(float)
        quants = self.env['stock.quant'].search([
            ('company_id','=',self.company_id.id),
            ('location_id','in',locations.ids), ('product_id','in',product_ids)])
        for quant in quants:
            quantities[(quant.product_id.id,quant.location_id.id)] += quant.quantity
        # Reconstruct historical quantities from current stock minus subsequent
        # completed moves, all in the product's inventory unit.
        moves = self.env['stock.move.line'].search([
            ('company_id','=',self.company_id.id), ('state','=','done'),
            ('date','>',cutoff), ('product_id','in',product_ids),
            '|', ('location_id','in',locations.ids), ('location_dest_id','in',locations.ids)])
        location_set = set(locations.ids)
        for ml in moves:
            if ml.location_id.id in location_set:
                quantities[(ml.product_id.id,ml.location_id.id)] += ml.quantity_product_uom
            if ml.location_dest_id.id in location_set:
                quantities[(ml.product_id.id,ml.location_dest_id.id)] -= ml.quantity_product_uom
        return quantities

    def _snapshot_lines(self, quantities):
        lines = [Command.clear()]
        for (pid,lid),qty in sorted(quantities.items()):
            product = self.env['product.product'].browse(pid)
            location = self.env['stock.location'].browse(lid)
            lines.append(Command.create({'product_id':pid, 'location_id':lid,
                'product_name_backup':product.display_name,
                'location_name_backup':location.complete_name, 'quantity':qty}))
        return lines

    def generate_reports(self):
        self.ensure_one()
        self.check_access('write')
        if self.state != 'borrador':
            raise ValidationError(_('Solo se puede generar un reporte en borrador.'))
        if not self.date_from or not self.date_to or self.date_from > self.date_to or self.date_to > fields.Datetime.now():
            raise ValidationError(_('Indique un intervalo válido sin fechas futuras.'))
        locations = self._scope_locations()
        initial, final = self._snapshot(self.date_from,locations), self._snapshot(self.date_to,locations)
        keys = initial.keys() | final.keys()
        # One completed movement touching the location is enough, even when a
        # receipt and dispatch offset each other. Initial cut is inclusive.
        moved = set()
        for ml in self.env['stock.move.line'].search([
            ('company_id','=',self.company_id.id), ('state','=','done'),
            ('date','>',self.date_from), ('date','<=',self.date_to),
            ('product_id','in',list({pid for pid,_ in keys})),
            '|', ('location_id','in',locations.ids), ('location_dest_id','in',locations.ids)]):
            if ml.quantity_product_uom:
                moved.update([(ml.product_id.id,ml.location_id.id),
                              (ml.product_id.id,ml.location_dest_id.id)])
        differences = [Command.clear()]
        for pid,lid in sorted(keys):
            before, after = initial.get((pid,lid),0), final.get((pid,lid),0)
            product = self.env['product.product'].with_company(self.company_id).browse(pid)
            if (pid,lid) in moved or before <= 0 or after <= 0 or product.uom_id.compare(before,after):
                continue
            location = self.env['stock.location'].browse(lid)
            differences.append(Command.create({'product_id':pid,'location_id':lid,
                'product_name_backup':product.display_name,'location_name_backup':location.complete_name,
                'quantity_from':before,'quantity_to':after,'quantity_difference':after-before,
                'barcode':product.barcode or '', 'lst_price':product.lst_price * after,
                'standard_price':product.standard_price * after, 'linea':product.x_ingresotk or '',
                'marca':product.marca_id.name or ''}))
        self.write({'report_lines_from':self._snapshot_lines(initial),
                    'report_lines_to':self._snapshot_lines(final),
                    'report_differences':differences,'state':'aprobado',
                    'generation_log': _('Unidades de inventario; cortes UTC; solo movimientos completados. Valoración con precios actuales.')})
        return True

    def exportar_excel(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.su and not self.env.user.has_group('base.group_allow_export'):
            raise AccessError(_('No tiene permiso para exportar.'))
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})

        # Crear hojas de Excel
        worksheet_sin_movimiento = workbook.add_worksheet('Productos sin movimientos')
        worksheet_product_from = workbook.add_worksheet('Inventario inicial')
        worksheet_product_to = workbook.add_worksheet('Inventario final')
        
        
        # Definir formatos
        currency_format = workbook.add_format({'num_format': 'L#,##0.00', 'align': 'center'})
        number_format = workbook.add_format({'num_format': '#,##0', 'align': 'center'})
        header_format = workbook.add_format({'bold': True, 'align': 'center'})
        
        # Función para escribir encabezados y datos en una hoja y ajustar el tamaño de las columnas
        def escribir_hoja(worksheet, encabezados, datos, col_widths, formatos):
            # Ajustar el tamaño de las columnas
            for col, width in enumerate(col_widths):
                worksheet.set_column(col, col, width)
            
            # Escribir los encabezados
            for col, encabezado in enumerate(encabezados):
                worksheet.write(0, col, encabezado, header_format)
            
            # Escribir los datos
            row = 1
            for record in datos:
                for col, value in enumerate(record):
                    worksheet.write(row, col, value, formatos[col])
                row += 1

        # Encabezados y anchos de columnas
        encabezados_lines_reports = ['Producto', 'Almacen', 'Cantidad al dia']
        col_widths_lines_reports = [45,30, 20]  # Ajusta estos valores según sea necesario
        formatos_lines_reports = [None, None, number_format]  # Formatos para cada columna
        
        encabezados_reports_differences = ['Codigo de barras', 'Producto', 'Cantidad inicial', 'Cantidad final', 'Movimiento', 'Precio de coste', 'Precio de venta', 'Linea', 'Marca']
        col_widths_reports_differences = [30,45, 25, 25, 25, 25, 25, 25, 25]  # Ajusta estos valores según sea necesario
        formatos_reports_differences = [None,None, number_format, number_format, number_format, number_format, number_format, None, None]  # Formatos para cada columna
        
        # Preparar los datos (usar campos backup para evitar acceso a relaciones rotas)
        datos_lines_from_report = [
            (
                record.product_name_backup if record.product_name_backup else 'Sin referencia',
                record.location_name_backup if record.location_name_backup else 'Sin referencia',
                record.quantity,
            )
            for record in self.report_lines_from
        ]
        
        datos_lines_to_report = [
            (
                record.product_name_backup if record.product_name_backup else 'Sin referencia',
                record.location_name_backup if record.location_name_backup else 'Sin referencia',
                record.quantity,
            )
            for record in self.report_lines_to
        ]

        datos_differences = [
            (
                record.barcode,
                record.product_name_backup if record.product_name_backup else 'Sin referencia',
                record.quantity_from,
                record.quantity_to,
                record.quantity_difference,
                record.standard_price,
                record.lst_price,
                record.linea,
                record.marca
            )
            for record in self.report_differences
        ]
        
        # Escribir datos en las hojas correspondientes y ajustar el tamaño de las columnas
        escribir_hoja(worksheet_sin_movimiento, encabezados_reports_differences, datos_differences, col_widths_reports_differences, formatos_reports_differences)
        escribir_hoja(worksheet_product_from, encabezados_lines_reports, datos_lines_from_report, col_widths_lines_reports, formatos_lines_reports)
        escribir_hoja(worksheet_product_to, encabezados_lines_reports, datos_lines_to_report, col_widths_lines_reports, formatos_lines_reports)
        
        workbook.close()
        output.seek(0)

        # Crear el adjunto
        attachment = self.env['ir.attachment'].create({
            'name': f'reporte_movimiento_inventario_{self.date_from}_{self.date_to}.xlsx',
            'type': 'binary',
            'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name, 'res_id': self.id, 'public': False,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        })

        # Devolver la acción para descargar el archivo
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    
    def generate_excel(self):
        return self.exportar_excel()


class StockReportLine(models.Model):
    _name = 'stock.report.line'
    _description = 'Stock Report Line'

    report_id_from = fields.Many2one(
        'stock.report.history', string="Reporte Inicial", ondelete='cascade')
    report_id_to = fields.Many2one(
        'stock.report.history', string="Reporte Final", ondelete='cascade')
    product_id = fields.Many2one(
        'product.product', string="Producto", required=True)
    product_name_backup = fields.Char('Nombre producto', help='Respaldo si el producto es eliminado')
    quantity = fields.Float(string="Cantidad al dia", required=True)
    location_id = fields.Many2one('stock.location', string="Ubicación")
    location_name_backup = fields.Char('Nombre ubicación', help='Respaldo si la ubicación es eliminada')
    product_name = fields.Char(string='Producto', compute='_compute_display_values', store=False)
    location_name = fields.Char(string='Ubicación', compute='_compute_display_values', store=False)
    #date_create = fields.Datetime(string="Create Date", required=True)

    @api.constrains('report_id_from','report_id_to','product_id','location_id')
    def _check_scope(self):
        for line in self:
            parents = line.report_id_from | line.report_id_to
            if bool(line.report_id_from) == bool(line.report_id_to) or len(parents) != 1:
                raise ValidationError(_('La línea requiere exactamente un reporte.'))
            if parents.company_id != self.env.company or line.product_id.company_id != parents.company_id or line.location_id.company_id != parents.company_id:
                raise AccessError(_('Producto y ubicación deben pertenecer a la empresa del reporte.'))

    @api.depends('product_id', 'product_name_backup', 'location_id', 'location_name_backup')
    def _compute_display_values(self):
        for record in self:
            try:
                record.product_name = record.product_name_backup if record.product_name_backup else False
            except Exception:
                record.product_name = False
            try:
                record.location_name = record.location_name_backup if record.location_name_backup else False
            except Exception:
                record.location_name = False


class StockReportDifference(models.Model):
    _name = 'stock.report.difference'
    _description = 'Stock Report Difference'

    report_id = fields.Many2one(
        'stock.report.history', string="Reporte", ondelete='cascade')
    product_id = fields.Many2one(
        'product.product', string="Producto", required=True)
    product_name_backup = fields.Char('Nombre producto', help='Respaldo si el producto es eliminado')
    quantity_from = fields.Float(string="Cantidad Inicial", required=True)
    quantity_to = fields.Float(string="Cantidad Final", required=True)
    quantity_difference = fields.Float(
        string="Movimiento", required=True)
    lst_price = fields.Float(string="Precio de venta", required=True)
    standard_price = fields.Float(string="Precio de coste", required=True)
    location_id = fields.Many2one('stock.location', string="Ubicación")
    location_name_backup = fields.Char('Nombre ubicación', help='Respaldo si la ubicación es eliminada')
    
    barcode = fields.Char(string="Barcode")
    linea = fields.Char(string="Linea")
    marca = fields.Char(string="Marca")
    product_name = fields.Char(string='Producto', compute='_compute_display_values', store=False)
    location_name = fields.Char(string='Ubicación', compute='_compute_display_values', store=False)

    @api.constrains('report_id','product_id','location_id')
    def _check_scope(self):
        for line in self:
            if not line.report_id or line.report_id.company_id != self.env.company or line.product_id.company_id != line.report_id.company_id or line.location_id.company_id != line.report_id.company_id:
                raise AccessError(_('Producto y ubicación deben pertenecer a la empresa del reporte.'))

    @api.depends('product_id', 'product_name_backup', 'location_id', 'location_name_backup')
    def _compute_display_values(self):
        for record in self:
            try:
                record.product_name = record.product_name_backup if record.product_name_backup else False
            except Exception:
                record.product_name = False
            try:
                record.location_name = record.location_name_backup if record.location_name_backup else False
            except Exception:
                record.location_name = False

