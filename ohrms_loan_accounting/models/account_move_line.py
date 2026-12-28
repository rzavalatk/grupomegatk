# -*- coding: utf-8 -*-
#############################################################################
#    A part of Open HRMS Project <https://www.openhrms.com>
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2024-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api,fields,models
from odoo.exceptions import UserError


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'
    loan_id = fields.Many2one('hr.loan',string='Historical employee loan',readonly=True,copy=False,groups='account.group_account_user')

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get('loan_id') for v in vals_list):
            raise UserError('Vinculo de prestamo historico: no se puede crear un asiento asociado desde el flujo antiguo.')
        return super().create(vals_list)

    def write(self, vals):
        if 'loan_id' in vals:
            raise UserError('Vinculo de prestamo historico de solo lectura.')
        return super().write(vals)

    def unlink(self):
        if self.sudo().filtered('loan_id'):
            raise UserError('No se elimina una linea contable vinculada a un prestamo historico pendiente de conciliacion.')
        return super().unlink()
