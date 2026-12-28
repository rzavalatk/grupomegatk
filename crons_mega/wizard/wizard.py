from odoo.exceptions import UserError
# -*- coding: utf-8 -*-
from odoo import fields, models


class ModelMail(models.TransientModel):
    _name = "account.cierre.mail"
    _description = "description"

    mail = fields.Char("Destinatarios")
    cc = fields.Char("CC")


    def obtener_mail(self):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")
