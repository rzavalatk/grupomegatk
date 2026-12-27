
from odoo import models, fields, api
import qrcode
from odoo.tools import BinaryBytes
from io import BytesIO

def generate_qr_code(value):
    qr = qrcode.QRCode(
             version=1,
             error_correction=qrcode.constants.ERROR_CORRECT_L,
             box_size=30,
             border=4)
    qr.add_data(value)
    qr.make(fit=True)
    img = qr.make_image()
    stream = BytesIO()
    img.save(stream, format="PNG")
    return BinaryBytes(stream.getvalue(), filename="invoice-qr.png")



class AccountMove(models.Model):
    _inherit = 'account.move'

    qr_image = fields.Binary("QR Code", compute='_generate_qr_code')
    qr_in_report = fields.Boolean('¿Añadir QR a la factura?')

    def _invoice_qr_target(self):
        self.ensure_one()
        if self.company_id.id == 8:
            base_url = 'https://megatk.net'
        elif self.company_id.id == 9:
            base_url = 'https://meditekhn.net'
        else:
            base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url') or ''
        # Only the normal portal login route; no access tokens or credentials.
        return "%s/web/login?redirect=/my/invoices/%s" % (base_url.rstrip('/'), self.id)

    @api.depends('company_id', 'state')
    def _generate_qr_code(self):
        for invoice in self:
            invoice.qr_image = generate_qr_code(invoice._invoice_qr_target()) if invoice.id else False
