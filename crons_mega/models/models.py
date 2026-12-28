from odoo.exceptions import UserError
# -*- coding: utf-8 -*-

from odoo import models, api, fields
from datetime import datetime as dt, timedelta
import datetime
import pytz
import time


class LineasFactura(models.Model):
    _inherit = "account.move.line"

    product_report_id = fields.Many2one("product.report")

class Marcas(models.Model):
    _inherit = "product.marca"

    setting_id = fields.Many2one("product.template")

class ReporteSemanal(models.Model):
    _name = "product.report.line"
    _description = "description"

    product_id = fields.Many2one("product.template","Producto")
    report_id = fields.Many2one("product.report")
    total_quantity = fields.Float("Cantidad Vendida")
    total_sold = fields.Monetary("Total Vendido")
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True,
                                  default=lambda self: self.env.user.company_id.currency_id)

class ReporteSemanal(models.Model):
    _name = "product.report"
    _order = "create_date desc"
    _description = "description"

    def _name_(self):
        for rec in self:
            rec.name = f"{rec.company_id.name or ''} ({rec.date_from or ''} / {rec.date_to or ''})"

    def _total(self):
        for rec in self:
            rec.total = sum(rec.line_invoices.filtered(lambda line: line.company_id == rec.company_id).mapped("price_total"))

    def _sub_total(self):
        for rec in self:
            rec.sub_total = sum(rec.line_invoices.filtered(lambda line: line.company_id == rec.company_id).mapped("price_subtotal"))

    def _tax_total(self):
        for rec in self:
            rec.tax_total = rec.total - rec.sub_total

    name = fields.Char(compute=_name_)
    date_from = fields.Date("De")
    date_to = fields.Date("A")
    line_report = fields.One2many("product.report.line","report_id","Lineas de Reporte")
    line_invoices = fields.One2many("account.move.line","product_report_id","Lineas de Factura")
    company_id = fields.Many2one("res.company","Compañia",default=lambda self : self.env.user.company_id.id)
    state = fields.Selection([
        ("draft", "Borrador"),
        ("init", "Iniciado"),
        ("proccess", "Proceso"),
        ("done", "Hecho"),
        ("cancel", "Cancelado")
    ], string="Estado", default="draft")
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True,
                                  default=lambda self: self.env.user.company_id.currency_id)
    total = fields.Monetary(compute=_total)
    sub_total = fields.Monetary(compute=_sub_total)
    tax_total = fields.Monetary(compute=_tax_total)

    def back_to_draft(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cancel_report(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def rangeDate(self,dateInit,dateEnd):
        dates = [
        dateInit + datetime.timedelta(n) for n in range(int((dateEnd - dateInit).days))
        ]
        return dates

    def init_report(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def proccess_line_report(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def send_email(self,email,cc):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cron_eject(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")
