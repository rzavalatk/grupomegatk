from odoo import models, fields, api, Command, _
from odoo.exceptions import AccessError, ValidationError

import logging
from datetime import datetime
from datetime import date
import time

import io
import base64
import xlsxwriter

_logger = logging.getLogger(__name__)

class CustomerPurchaseReport(models.Model):
    _name = 'customer.purchase.report'
    _description = 'Customer No Purchase Report'

    def _build_report_name(self, company_id=False, date_from=False, date_to=False):
        def _fmt(d):
            if not d:
                return ''
            try:
                # date/datetime -> YYYY-MM-DD
                if hasattr(d, 'strftime'):
                    return d.strftime('%Y-%m-%d')
                return str(d)
            except Exception:
                return str(d)

        company_name = ''
        if company_id:
            try:
                company = self.env['res.company'].browse(int(company_id))
                if company and company.exists():
                    company_name = (company.name or '').upper()
            except Exception:
                company_name = ''

        dfrom = _fmt(date_from)
        dto = _fmt(date_to)
        if company_name and dfrom and dto:
            return f"Reporte de Clientes inactivos de {company_name} del {dfrom} al {dto}"
        return 'Reporte de Clientes inactivos'

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('company_id', self.env.company.id) != self.env.company.id:
                raise AccessError(_('El reporte debe pertenecer a la empresa actual.'))
            if not vals.get('name'):
                vals['name'] = self._build_report_name(self.env.company.id,
                    vals.get('date_from'), vals.get('date_to'))
        return super().create(vals_list)

    def write(self, vals):
        if 'company_id' in vals and any(record.company_id.id != vals['company_id'] for record in self):
            raise AccessError(_('No se puede reasignar la empresa del reporte.'))
        if not vals.get('name') and {'date_from','date_to'}.intersection(vals):
            for record in self:
                incoming = dict(vals, name=record._build_report_name(record.company_id.id,
                    vals.get('date_from',record.date_from), vals.get('date_to',record.date_to)))
                super(CustomerPurchaseReport,record).write(incoming)
            return True
        return super().write(vals)

    @api.onchange('date_from','date_to','company_id')
    def _onchange_date_from(self):
        self.name = self._build_report_name(self.company_id.id if self.company_id else False, self.date_from, self.date_to)
    
    
    report_lines_from_customer_purchase = fields.One2many(
        'customer.purchase.report.line', 'report_purchase_customers', string="Clientes que compraron en el intervalo de tiempo 1", readonly=True)
    
    report_lines_to_customer_purchase = fields.One2many(
        'customer.purchase.report.line', 'report_to_purchase_customer', string="Clientes que compraron en el intervalo de tiempo 2", readonly=True)

    report_differences = fields.One2many(
        'customer.purchase.report.line.difference', 'report_id', string="Report Differences", readonly=True)
    
    report_differences_OI = fields.One2many(
        'customer.purchase.report.line.difference', 'report_id_OI', string="Report Differences", readonly=True)
    
    name = fields.Char(string="Nombre de reporte", required=False, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company.id, readonly=True, required=True)
    date_from = fields.Date(string='Start Date', required=True)
    date_to = fields.Date(string='End Date', required=True)
    
    date_from_i2 = fields.Date(string='Fencha inicio', required=True)
    date_to_i2 = fields.Date(string='Fecha final', required=True)
    
    state = fields.Selection([
        ('borrador', 'Borrador'),
        ('aprobado', 'Aprobado'),
        ('rechazado', 'Rechazado'),
        ], default='borrador')
    
    def volver_borrador(self):
        self.ensure_one()
        self.check_access('write')
        self.write({'state':'borrador'})
        return True

    def _purchase_totals(self,date1,date2):
        self.ensure_one()
        moves = self.env['account.move'].with_company(self.company_id).search([
            ('company_id','=',self.company_id.id), ('invoice_date','>=',date1),
            ('invoice_date','<=',date2), ('state','=','posted'), ('move_type','=','out_invoice')
        ], order='invoice_date desc, id desc')
        totals = {}
        for move in moves:
            partner = move.partner_id
            if not partner:
                continue
            if partner.company_id and partner.company_id != self.company_id:
                raise ValidationError(_('Hay una factura con cliente de otra empresa. Revise su clasificación antes de generar.'))
            row = totals.setdefault(partner.id, {
                'partner_id':partner.id, 'last_purchase':move.id,
                'last_purchase_number':move.name or move.display_name,
                'purchase_date':move.invoice_date,
                'purchase_comercial':partner.with_company(self.company_id).user_id.id,
                'purchase_term_id':move.invoice_payment_term_id.display_name or '',
                'purchase_amount':0.0})
            # Use posted company-currency gross totals, preserving legacy
            # out_invoice-only semantics (credit notes are not included).
            row['purchase_amount'] += move.amount_total_signed
        return totals

    def generate_reports(self):
        self.ensure_one()
        self.check_access('write')
        if self.company_id != self.env.company:
            raise AccessError(_('Seleccione la empresa del reporte.'))
        if self.state != 'borrador':
            raise ValidationError(_('Solo se puede generar un reporte en borrador.'))
        if self.date_from > self.date_to or self.date_from_i2 > self.date_to_i2:
            raise ValidationError(_('Indique dos intervalos válidos.'))
        first = self._purchase_totals(self.date_from,self.date_to)
        second = self._purchase_totals(self.date_from_i2,self.date_to_i2)
        same, missing = [Command.clear()], [Command.clear()]
        for partner_id,row in first.items():
            amount2 = second.get(partner_id,{}).get('purchase_amount',0)
            vals = {'partner_id':partner_id,'company_id':self.company_id.id,
                    'comercial':row['purchase_comercial'],'amount_first':row['purchase_amount'],
                    'amount_second':amount2,'amount_total':row['purchase_amount']+amount2}
            (same if partner_id in second else missing).append(Command.create(vals))
        self.write({'report_lines_from_customer_purchase':[Command.clear()]+[Command.create(v) for v in first.values()],
                    'report_lines_to_customer_purchase':[Command.clear()]+[Command.create(v) for v in second.values()],
                    'report_differences':same,'report_differences_OI':missing,'state':'aprobado'})
        return True

    def exportar_excel(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.su and not self.env.user.has_group('base.group_allow_export'):
            raise AccessError(_('No tiene permiso para exportar.'))
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})

        # Crear hojas de Excel
        worksheet_lines_from_customer = workbook.add_worksheet('Clientes Intervalo 1')
        worksheet_lines_to_customer = workbook.add_worksheet('Clientes Intervalo 2')
        worksheet_differences = workbook.add_worksheet('Compraron en ambos')
        worksheet_differences_OIz9c = workbook.add_worksheet('Sin compras intervalo 2')

        # Función para escribir encabezados y datos en una hoja y ajustar el tamaño de las columnas
        def escribir_hoja(worksheet, encabezados, datos, col_widths):
            # Ajustar el tamaño de las columnas
            for col, width in enumerate(col_widths):
                worksheet.set_column(col, col, width)
            
            # Escribir los encabezados
            for col, encabezado in enumerate(encabezados):
                worksheet.write(0, col, encabezado)
            
            # Escribir los datos
            row = 1
            for record in datos:
                for col, value in enumerate(record):
                    worksheet.write(row, col, value)
                row += 1

        # Encabezados y anchos de columnas
        encabezados_lines_customer = ['Cliente', 'Última Compra', 'Fecha Compra', 'Comercial', f'Total comprado ({self.company_id.currency_id.name})', 'Término de Pago']
        col_widths_lines_customer = [30, 20, 15, 20, 20, 25]
        
        encabezados_differences = ['Cliente', 'Comercial', f'Total intervalo 1 ({self.company_id.currency_id.name})', 'Total intervalo 2', 'Total general']
        col_widths_differences = [30, 20, 20, 20, 20]

        # Preparar los datos (usar directamente campos guardados, no campos calculados)
        def safe_excel_row_lines(*fields):
            """Retorna tupla de valores seguros para Excel, manejando fechas y valores None"""
            try:
                result = []
                for f in fields:
                    if f is None or f is False:
                        result.append('Sin referencia')
                    elif isinstance(f, (date, datetime)):
                        # Convertir fechas a string
                        result.append(str(f))
                    elif isinstance(f, (int, float)):
                        # Mantener números como son
                        result.append(f)
                    else:
                        # Para strings y otros, usar como están
                        result.append(f if f else 'Sin referencia')
                return tuple(result)
            except Exception:
                return tuple('Sin referencia' for _ in fields)

        datos_lines_from_customer = [
            safe_excel_row_lines(
                record.partner_name,
                record.last_purchase_number or 'Sin factura',  # Usar directamente el número guardado
                record.purchase_date,
                record.purchase_comercial_name,
                record.purchase_amount,
                record.purchase_term_id
            )
            for record in self.report_lines_from_customer_purchase
        ]

        datos_lines_to_customer = [
            safe_excel_row_lines(
                record.partner_name,
                record.last_purchase_number or 'Sin factura',  # Usar directamente el número guardado
                record.purchase_date,
                record.purchase_comercial_name,
                record.purchase_amount,
                record.purchase_term_id
            )
            for record in self.report_lines_to_customer_purchase
        ]

        datos_differences = [
            safe_excel_row_lines(
                record.partner_name,
                record.comercial_name,
                record.amount_first,
                record.amount_second,
                record.amount_total
            )
            for record in self.report_differences
        ]

        datos_differences_OIz9c = [
            safe_excel_row_lines(
                record.partner_name,
                record.comercial_name,
                record.amount_first,
                record.amount_second,
                record.amount_total
            )
            for record in self.report_differences_OI
        ]

        # Escribir datos en las hojas correspondientes y ajustar el tamaño de las columnas
        escribir_hoja(worksheet_lines_from_customer, encabezados_lines_customer, datos_lines_from_customer, col_widths_lines_customer)
        escribir_hoja(worksheet_lines_to_customer, encabezados_lines_customer, datos_lines_to_customer, col_widths_lines_customer)
        escribir_hoja(worksheet_differences, encabezados_differences, datos_differences, col_widths_differences)
        escribir_hoja(worksheet_differences_OIz9c, encabezados_differences, datos_differences_OIz9c, col_widths_differences)

        workbook.close()
        output.seek(0)

        # Crear el adjunto
        attachment = self.env['ir.attachment'].create({
            'name': 'reporte_de_actividad_clientes.xlsx',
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
 
    def exportar_excel_intervalo(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.su and not self.env.user.has_group('base.group_allow_export'):
            raise AccessError(_('No tiene permiso para exportar.'))
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})

        # Crear hojas de Excel
        worksheet_lines_from_customer = workbook.add_worksheet('Clientes que mas compraron')

        # Función para escribir encabezados y datos en una hoja y ajustar el tamaño de las columnas
        def escribir_hoja(worksheet, encabezados, datos, col_widths):
            # Ajustar el tamaño de las columnas
            for col, width in enumerate(col_widths):
                worksheet.set_column(col, col, width)
            
            # Escribir los encabezados
            for col, encabezado in enumerate(encabezados):
                worksheet.write(0, col, encabezado)
            
            # Escribir los datos
            row = 1
            for record in datos:
                for col, value in enumerate(record):
                    worksheet.write(row, col, value)
                row += 1

        # Encabezados y anchos de columnas
        encabezados_lines_customer = ['Cliente', 'Última Compra', 'Fecha Compra', 'Comercial', f'Total comprado ({self.company_id.currency_id.name})', 'Término de Pago']
        col_widths_lines_customer = [30, 20, 15, 20, 20, 25]
    
        # Preparar los datos (usar directamente campos guardados)
        def safe_excel_row_lines(*fields):
            """Retorna tupla de valores seguros para Excel, manejando fechas y valores None"""
            try:
                result = []
                for f in fields:
                    if f is None or f is False:
                        result.append('Sin referencia')
                    elif isinstance(f, (date, datetime)):
                        # Convertir fechas a string
                        result.append(str(f))
                    elif isinstance(f, (int, float)):
                        # Mantener números como son
                        result.append(f)
                    else:
                        # Para strings y otros, usar como están
                        result.append(f if f else 'Sin referencia')
                return tuple(result)
            except Exception:
                return tuple('Sin referencia' for _ in fields)

        datos_lines_from_customer = [
            safe_excel_row_lines(
                record.partner_name,
                record.last_purchase_number or 'Sin factura',  # Usar directamente el número guardado
                record.purchase_date,
                record.purchase_comercial_name,
                record.purchase_amount,
                record.purchase_term_id
            )
            for record in sorted(self.report_lines_from_customer_purchase, key=lambda x: x.purchase_amount, reverse=True)
        ]

       

        # Escribir datos en las hojas correspondientes y ajustar el tamaño de las columnas
        escribir_hoja(worksheet_lines_from_customer, encabezados_lines_customer, datos_lines_from_customer, col_widths_lines_customer)


        workbook.close()
        output.seek(0)

        # Crear el adjunto
        attachment = self.env['ir.attachment'].create({
            'name': 'reporte_de_compras_clientes.xlsx',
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

            
        

class CustomerReportLine(models.Model):
    _name = 'customer.purchase.report.line'
    _description = 'Customer purchase Report Line'
    
    
    report_purchase_customers = fields.Many2one(
        'customer.purchase.report', string="Clientes que compraron en el intervalo de tiempo 1", ondelete='cascade')
    
    report_to_purchase_customer = fields.Many2one(
        'customer.purchase.report', string="Clientes que compraron en el intervalo de tiempo 2", ondelete='cascade')
    
    partner_id = fields.Many2one('res.partner', string='Customer')
    last_purchase = fields.Many2one('account.move', string='Ultima compra')
    last_purchase_number = fields.Char('Número de factura', help='Respaldo si la factura es eliminada')
    purchase_date = fields.Date('Fecha ultima compra')
    purchase_comercial = fields.Many2one('res.users', string='Comercial del cliente')
    purchase_amount = fields.Float('Total comprado')
    purchase_term_id = fields.Char('Termino de pago ultima compra')
    partner_name = fields.Char(string='Cliente', compute='_compute_display_values', store=False)
    last_purchase_name = fields.Char(string='Última compra', compute='_compute_display_values', store=False)
    purchase_comercial_name = fields.Char(string='Comercial', compute='_compute_display_values', store=False)
    #location_id = fields.Many2one('stock.location', string="Location", required=True)
    #date_create = fields.Datetime(string="Create Date", required=True)

    @api.constrains('report_purchase_customers','report_to_purchase_customer','partner_id','last_purchase')
    def _check_report_scope(self):
        for line in self:
            parents = line.report_purchase_customers | line.report_to_purchase_customer
            if bool(line.report_purchase_customers) == bool(line.report_to_purchase_customer) or len(parents) != 1:
                raise ValidationError(_('La línea requiere exactamente un reporte.'))
            if parents.company_id != self.env.company or (line.partner_id.company_id and line.partner_id.company_id != parents.company_id) or (line.last_purchase and (line.last_purchase.company_id != parents.company_id or line.last_purchase.partner_id != line.partner_id)):
                raise AccessError(_('La factura y el cliente deben corresponder a la empresa del reporte.'))

    @api.depends('partner_id', 'last_purchase', 'last_purchase_number', 'purchase_comercial')
    def _compute_display_values(self):
        for record in self:
            try:
                record.partner_name = record.partner_id.display_name if record.partner_id else False
            except Exception:
                record.partner_name = False
            # Mostrar número/ID guardado (siempre disponible aunque factura sea eliminada)
            try:
                record.last_purchase_name = record.last_purchase_number if record.last_purchase_number else False
            except Exception:
                record.last_purchase_name = False
            try:
                record.purchase_comercial_name = record.purchase_comercial.name if record.purchase_comercial else False
            except Exception:
                record.purchase_comercial_name = False
    
class CustomerReportLineDifference(models.Model):
    _name = 'customer.purchase.report.line.difference'
    _description = 'Customer purchase Report Line difference'

    report_id = fields.Many2one(
        'customer.purchase.report', string="Reporte", ondelete='cascade')
    
    report_id_OI = fields.Many2one(
        'customer.purchase.report', string="Reporte", ondelete='cascade')
    
    partner_id = fields.Many2one('res.partner', string='Customer')
    company_id = fields.Many2one('res.company', string='Compañia')
    email = fields.Text('email')
    phone = fields.Text('telefono')
    comercial = fields.Many2one('res.users', string='Comercial del cliente')
    amount_first = fields.Float('Total comprado primer intervalo')
    amount_second = fields.Float('Total comprado segundo intervalo')
    amount_total = fields.Float('Total comprado')
    partner_name = fields.Char(string='Cliente', compute='_compute_display_values', store=False)
    comercial_name = fields.Char(string='Comercial', compute='_compute_display_values', store=False)

    @api.constrains('report_id','report_id_OI','partner_id','company_id')
    def _check_report_scope(self):
        for line in self:
            parents = line.report_id | line.report_id_OI
            if bool(line.report_id) == bool(line.report_id_OI) or len(parents) != 1:
                raise ValidationError(_('La línea requiere exactamente un reporte.'))
            if parents.company_id != self.env.company or (line.company_id and line.company_id != parents.company_id) or (line.partner_id.company_id and line.partner_id.company_id != parents.company_id):
                raise AccessError(_('El cliente debe corresponder a la empresa del reporte.'))

    @api.depends('partner_id', 'comercial')
    def _compute_display_values(self):
        for record in self:
            try:
                record.partner_name = record.partner_id.display_name if record.partner_id else False
            except Exception:
                record.partner_name = False
            try:
                record.comercial_name = record.comercial.name if record.comercial else False
            except Exception:
                record.comercial_name = False
    