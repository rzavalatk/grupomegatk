from odoo import fields, models

#Formulario al crear una marca
class ProductMarca(models.Model):
    _name = 'product.marca'
    _order = 'name asc'

    name = fields.Char("Nombre")
    company_id = fields.Many2one("res.company", "Empresa", default=lambda self: self.env.user.company_id, required=True)
    active = fields.Boolean(string='Activo', default=True)
