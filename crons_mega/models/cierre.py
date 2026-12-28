# -*- coding: utf-8 -*-
from odoo import models, api, fields
from datetime import datetime
from odoo.exceptions import UserError
import pytz
import time
from datetime import date

import logging

_logger = logging.getLogger(__name__)

class Facturas(models.Model):
    _inherit = "account.move"

    cierre_id = fields.Many2one("account.cierre")

class CierreDiario(models.Model):
    _name = "account.cierre"
    _order = "create_date desc"
    _description = "Account Cierre"

    regions_list = [
        ("San Pedro Sula", "SPS"),
        ("Tegucigalpa", "TGU"),
    ]

    def _get_region_values(self):
        region_map = {
            'San Pedro Sula': ['San Pedro Sula', 'SPS'],
            'Tegucigalpa': ['Tegucigalpa', 'TGU'],
        }
        return region_map.get(self.region, [self.region])

    def _get_canales_ids(self):
        if self.region == self.regions_list[1][0]:
            return [35, 36, 37, 38, 39, 45, 47, 53]
        if self.region == self.regions_list[0][0]:
            return [43, 41, 46, 58, 44]
        return [50, 49]

    def _get_other_region_canales_ids(self):
        """Devuelve los canales de la region CONTRARIA.
        Se usa para excluir facturas de la otra region cuando
        account.move no tiene campo region propio."""
        if self.region == self.regions_list[1][0]:  # TGU → excluir SPS
            return [43, 41, 46, 58, 44]
        if self.region == self.regions_list[0][0]:  # SPS → excluir TGU
            return [35, 36, 37, 38, 39, 45, 47, 53]
        return []

    def _recorrec_lines(self, field):
        total = 0
        for item in self.cierre_line_ids:
            if field == 'total':
                total += item.total
            if field == 'cobrado':
                total += item.cobrado
            if field == 'facturado':
                total += item.facturado
        return round(total, 2)

    def _total_cobrado(self):
        for rec in self:
            rec.total_cobrado = rec._recorrec_lines("cobrado")

    def _total(self):
        for rec in self:
            rec.total = rec._recorrec_lines("total")

    def _total_facturado(self):
        for rec in self:
            rec.total_facturado = rec._recorrec_lines("facturado")

    def _team_id(self):
        if self.region == "San Pedro Sula":
            self.team_id = 43

    @api.depends('company_id', 'date')
    def _name_(self):
        for record in self:
            if record.company_id and record.date:
                record.name = "%s - %s" % (
                    record.company_id.name,
                    record.date.strftime("%d/%m/%Y"),
                )
            elif record.company_id:
                record.name = record.company_id.name
            else:
                record.name = ""

    name = fields.Char(compute=_name_)
    cierre_line_ids = fields.One2many(
        "account.cierre.line", "cierre_id", string="Lineas de Cierre")
    company_id = fields.Many2one(
        "res.company", "Compañia", default=lambda self: self.env.company.id)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True,
                                  default=lambda self: self.env.company.currency_id)
    total_facturado = fields.Monetary(
        "Total Facturado", compute=_total_facturado)
    facturas_ids = fields.One2many("account.move", "cierre_id", "Facturas")
    total_cobrado = fields.Monetary("Total Cobrado", compute=_total_cobrado)
    total = fields.Monetary("Total Cobrado", compute=_total)
    promedio_mensual = fields.Monetary("Promedio mensual",)
    promedio_anual = fields.Monetary("Promedio anual")
    region = fields.Selection(
        regions_list, string="Region/Zona", required=True)
    date = fields.Date("Fecha")
    ganancia_diaria = fields.Monetary("Ganancia Diaria",)

    logs = fields.Text("Registros", default="")
    state = fields.Selection([
        ("draft", "Borrador"),
        ("init", "Iniciado"),
        ("proccess", "Proceso"),
        ("done", "Hecho"),
        ("cancel", "Cancelado")
    ], string="Estado", default="draft")

    def _validate_manual_context(self):
        self.ensure_one()
        if not self.company_id:
            raise UserError("Debe seleccionar una compañia antes de iniciar/procesar el cierre.")
        if not self.date:
            raise UserError("Debe seleccionar una fecha para ejecutar el cierre manualmente.")
        if not self.region:
            raise UserError("Debe seleccionar una region/zona para ejecutar el cierre manualmente.")

    def volver_borrador(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cancel(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def iniciar_cierre(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def register_ids(self, obj, name):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def register_list(self, lists, name):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def procesar_cierre(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def procesar_promedio_mensual(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def procesar_promedio_anual(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def send_email(self, email, cc=""):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cron_eject(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def go_to_view_tree(self):
        self.check_access("read")
        return {"name":"Cierre historico","type":"ir.actions.act_window","res_model":self._name,"view_mode":"list,form","target":"current","domain":[("company_id","=",self.env.company.id)]}

class CierreDiarioLine(models.Model):
    _name = "account.cierre.line"
    _description = "description"

    @api.depends('cobrado', 'facturado', 'credito')
    def _total(self):
        for record in self:
            if record.credito:
                total = record.facturado
            else:
                total = record.cobrado + record.facturado
            record.total = round(total, 2)

    @api.depends('credito', 'journal_id.name')
    def _name_(self):
        for record in self:
            if record.credito:
                record.name = "Al credito"
            else:
                record.name = record.journal_id.name

    name = fields.Char("Nombre", compute=_name_)
    cierre_id = fields.Many2one("account.cierre")
    journal_id = fields.Many2one("account.journal")
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True,
                                  default=lambda self: self.env.user.company_id.currency_id)
    facturado = fields.Monetary("Facturado", default=0)
    cobrado = fields.Monetary("Cobrado", default=0)
    total = fields.Monetary("Total", compute=_total)
    credito = fields.Boolean("Es Crédito")

    def toggle_credito(self):
        raise UserError("Registros historicos de solo lectura.")
