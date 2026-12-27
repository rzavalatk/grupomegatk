from base64 import b64decode
from unittest.mock import patch
from odoo import Command
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.invoice_qr_code.models.invoice import generate_qr_code


@tagged('post_install', '-at_install')
class TestSyntheticInvoiceQR(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Invoice QR tests require isolated synthetic lab')

    def test_qr_targets_portal_login_not_token_or_external_service(self):
        fiscal_role = self.env.ref('sar.sar_fiscal_seq_user', raise_if_not_found=False)
        if fiscal_role:
            self.env.user.sudo().write({'group_ids': [Command.link(fiscal_role.id)]})
        invoice = self.env['account.move'].create({'move_type':'out_invoice',
            'partner_id':self.partner_a.id, 'company_id':self.env.company.id})
        target = invoice._invoice_qr_target()
        self.assertTrue(target.endswith('/web/login?redirect=/my/invoices/%s' % invoice.id))
        self.assertNotIn('access_token',target)
        self.assertTrue(b64decode(generate_qr_code(target)).startswith(b'\x89PNG\r\n\x1a\n'))
        with patch('odoo.addons.invoice_qr_code.models.invoice.generate_qr_code', wraps=generate_qr_code) as generator:
            invoice._generate_qr_code()
            generator.assert_called_once_with(target)
        self.assertTrue(b64decode(invoice.qr_image).startswith(b'\x89PNG'))
