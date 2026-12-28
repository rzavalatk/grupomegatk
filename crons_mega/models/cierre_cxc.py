from odoo.exceptions import UserError
# -*- coding: utf-8 -*-
from odoo import models, api, fields
from datetime import datetime
import pytz
import time
import json


class CXC(models.Model):
    _name = "account.cierre.cxc"
    _order = "create_date desc"
    _description = "description"

    def _name_(self):
        for rec in self:
            rec.name = f"{rec.company_id.name or ''} - {rec.date or ''}"


    name = fields.Char(compute=_name_)
    cierre_cxc_line_ids = fields.One2many(
        "account.cierre.cxc.line", "cierre_cxc_id", string="Lineas de Cierre CXC")
    moves_ids = fields.One2many(
        "account.move.line", "cierre_cxc_id", string="Lineas de Movimientos")
    company_id = fields.Many2one(
        "res.company", "Compañia", default=lambda self: self.env.user.company_id.id)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True,
                                  default=lambda self: self.env.user.company_id.currency_id)
    total = fields.Monetary("Total")
    date = fields.Date("Fecha")
    logs = fields.Text("Registros", default="")
    state = fields.Selection([
        ("draft", "Borrador"),
        ("init", "Iniciado"),
        ("add_move", "Obtener Movimientos"),
        ("proccess", "Proceso"),
        ("done", "Hecho"),
        ("cancel", "Cancelado")
    ], string="Estado", default="draft")

    def come_back_draft(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cancel(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def init_cierre_cxc(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def add_move(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def proccess_cierre(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def send_email(self, mail, cc):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def cron_eject(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def go_to_view_tree(self):
        self.check_access("read")
        return {"name":"Cierre CXC historico","type":"ir.actions.act_window","res_model":self._name,"view_mode":"list,form","target":"current","domain":[("company_id","=",self.env.company.id)]}

class CXCLine(models.Model):
    _name = "account.cierre.cxc.line"
    _description = "description"

    def _name_(self):

        for record in self:
            self.name = record.account_id.name

    cierre_cxc_id = fields.Many2one("account.cierre.cxc")
    name = fields.Char("Nombre", compute=_name_)
    account_id = fields.Many2one("account.account")
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True,
                                  default=lambda self: self.env.user.company_id.currency_id)
    debe = fields.Monetary("Debe")
    haber = fields.Monetary("Haber")

class Movimiento(models.Model):
    _inherit = "account.move.line"

    cierre_cxc_id = fields.Many2one("account.cierre.cxc")
