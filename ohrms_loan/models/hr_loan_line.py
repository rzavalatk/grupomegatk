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
from odoo import api, fields, models
from odoo.exceptions import UserError


class HrLoanLine(models.Model):
    _name = 'hr.loan.line'
    _description = 'Historical employee loan installment'
    date = fields.Date(required=True,readonly=True)
    employee_id = fields.Many2one('hr.employee',readonly=True)
    amount = fields.Float(required=True,readonly=True)
    paid = fields.Boolean(readonly=True)
    loan_id = fields.Many2one('hr.loan',readonly=True)
    # Store the original ID for reconciliation; never use this relation to deduct or calculate payroll.
    payslip_id = fields.Many2one('hr.payslip',readonly=True,copy=False,groups='hr.group_hr_manager')

    def _legacy_blocked(self,*args,**kwargs):
        raise UserError('Cuota historica: no se puede cobrar, recalcular ni cambiar su conciliacion.')

    @api.model_create_multi
    def create(self, vals_list):
        return self._legacy_blocked()

    write = unlink = action_paid_amount = _legacy_blocked
