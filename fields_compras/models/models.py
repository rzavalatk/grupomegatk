# -*- coding: utf-8 -*-

from odoo import models, api, fields


class Payment(models.Model):
    _inherit = 'account.payment'
    
    regiones = [0,'Nicaragua','San Pedro Sula','Tegucigalpa']
    region = fields.Selection([
        ('Tegucigalpa','TGU'),
        ('San Pedro Sula','SPS'),
        ('Nicaragua','NIC'),
    ],string="Región",required=True,
    default=lambda self: {'1': 'Nicaragua', '2': 'San Pedro Sula', '3': 'Tegucigalpa'}.get(self.env.user.ubicacion_vendedor))


class SalesTeam(models.Model):
    """Agrega campo región al equipo de ventas para poder filtrar
    facturas por región sin depender de listas hardcodeadas de IDs."""
    _inherit = 'crm.team'

    region = fields.Selection([
        ('Tegucigalpa', 'TGU'),
        ('San Pedro Sula', 'SPS'),
        ('Nicaragua', 'NIC'),
    ], string="Región")

class ModelCompras(models.Model):
    _inherit = 'purchase.order'

    cubing = fields.Float(string="Cubicaje Total",)
    weight = fields.Float("Peso total")
    code_reference = fields.Char("Código de Referencia")
    origin_city = fields.Char("Ciudad de origen")
    
class Productos(models.Model):
    _inherit = 'product.template'

    ala = fields.Char("Ala")
    estante = fields.Char("Estante")
    nivel = fields.Char("Nivel")

class ModelImport(models.Model):
    _inherit = 'import.product.mega'

    @api.depends('import_line_id.product_id.marca_id')
    def _brand_produt(self):
        for rec in self:
            brand = rec.import_line_id[:1].product_id.marca_id
            rec.brand_produt = brand
            rec.brand_name = brand.name or False

    brand_produt = fields.Many2one('product.marca', 'Marca', compute='_brand_produt', store=True)
    brand_name = fields.Char(compute='_brand_produt', store=True)
