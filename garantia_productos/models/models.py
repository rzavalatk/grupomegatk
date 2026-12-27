# -*- coding: utf-8 -*-

from odoo import models, api, fields, _
from odoo.exceptions import UserError


class MoveLine(models.Model):
    _inherit = "stock.move.line"
    
    
    x_serie = fields.Char("No. Serie")
    

class Move(models.Model):
    _inherit = "stock.move"
    
    
    x_period = fields.Char("Tiempo Garantía")


class Stock(models.Model):
    _inherit = "stock.picking"
        
        
    def letter_of_warranty(self):
        self.check_access('read')
        if any(p.state != 'done' for p in self):
            raise UserError(_('La garantia solo se imprime para entregas completadas.'))
        return self.env.ref('garantia_productos.stock_picking_letter_warrenty_custom').report_action(self, config=False)