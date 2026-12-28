from odoo.exceptions import UserError
# -*- coding: utf-8 -*-

from odoo import models, api, fields
from datetime import datetime as dt
import pytz
import time


class ReviewRules(models.Model):
    _name = "orderpoint.review.rules"
    _order = "create_date desc"
    _description = "description"

    def _name_(self):
        for rec in self:
            rec.name = f"{rec.company_id.name or ''} - {rec.date or ''}"

    def _send(self):
        for rec in self:
            rec.send = bool(rec.warehouse_ids)

    name = fields.Char(compute=_name_)
    date = fields.Date("Fecha",default=dt.today().date())
    send = fields.Boolean(compute=_send)
    warehouse_ids = fields.Many2many("stock.warehouse.orderpoint","review_id",string="Reglas")
    company_id = fields.Many2one("res.company","Compañia",default=lambda self: self.env.user.company_id.id)
    state = fields.Selection([
        ("draft", "Borrador"),
        ("init", "Iniciado"),
        ("done", "Hecho"),
        ("cancel", "Cancelado")
    ], string="Estado", default="draft")

    def back_to_draft(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cancel_review(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def init_review(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def send_email(self, email, cc=""):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cron_eject(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

class Warehouse(models.Model):
    _inherit = "stock.warehouse.orderpoint"

    review_id = fields.Many2one("orderpoint.review.rules")

    def search_quantity_minimal(self):
        self.check_access("read")
        return self.search([("company_id","=",self.env.company.id)]).filtered(lambda rule: rule.qty_forecast <= rule.product_min_qty).ids
