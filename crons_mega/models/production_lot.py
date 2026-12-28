from odoo import models, _
from odoo.exceptions import UserError

class Lots(models.Model):
    _inherit = 'stock.lot'

    def send_email(self,email,cc="",contexto=None):
        raise UserError(_('Aviso anterior desactivado hasta validar destinatarios.'))

    def review_date_expired(self):
        raise UserError(_('Use la consulta nativa de lotes; no se enviaran avisos automaticamente.'))
