# -*- coding: utf-8 -*-

from odoo import models, fields, api

# class /home/rzavala/odoo/grupomegatk12/reportes_mega(models.Model):
#     _name = '/home/rzavala/odoo/grupomegatk12/reportes_mega./home/rzavala/odoo/grupomegatk12/reportes_mega'

#     name = fields.Char()
#     value = fields.Integer()
#     value2 = fields.Float(compute="_value_pc", store=True)
#     description = fields.Text()
#
#     @api.depends('value')
#     def _value_pc(self):
#         self.value2 = float(self.value) / 100

class ResPartner(models.Model):
    _inherit = "res.partner"

    # Odoo 18 stored this separately from the tax identifier. Preserve print compatibility.
    company_registry = fields.Char(string="Company ID (legacy print)", index="btree_not_null")


class ResCompany(models.Model):
    _inherit = "res.company"

    company_registry = fields.Char(related="partner_id.company_registry", readonly=False, string="Company ID (legacy print)")
