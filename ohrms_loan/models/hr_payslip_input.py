# -*- coding: utf-8 -*-
#############################################################################
#    A part of Open HRMS Project <https://www.openhrms.com>
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2023-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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


class HrPayslipInput(models.Model):
    _inherit = 'hr.payslip.input'
    loan_line_id = fields.Many2one('hr.loan.line',readonly=True,copy=False,groups='hr.group_hr_manager')
    date_to = fields.Date(readonly=True,copy=False,groups='hr.group_hr_manager')

    @api.model_create_multi
    def create(self, vals_list):
        if any(v.get('loan_line_id') or v.get('date_to') for v in vals_list):
            raise UserError('Vinculo historico de prestamo no disponible para nuevas entradas de nomina.')
        return super().create(vals_list)

    def write(self, vals):
        if {'loan_line_id','date_to'} & set(vals):
            raise UserError('Vinculo historico de prestamo de solo lectura.')
        return super().write(vals)

    def unlink(self):
        if self.sudo().filtered('loan_line_id'):
            raise UserError('No se elimina una entrada de nomina vinculada a una cuota historica pendiente de conciliacion.')
        return super().unlink()
