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
from datetime import datetime
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import UserError


class HrLoan(models.Model):
    _name = 'hr.loan'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Historical employee loan'

    name = fields.Char(readonly=True)
    date = fields.Date(readonly=True)
    employee_id = fields.Many2one('hr.employee', required=True, readonly=True)
    department_id = fields.Many2one('hr.department', related='employee_id.department_id', readonly=True)
    installment = fields.Integer(readonly=True)
    payment_date = fields.Date(required=True, readonly=True)
    loan_lines = fields.One2many('hr.loan.line','loan_id',readonly=True)
    company_id = fields.Many2one('res.company',readonly=True,index=True)
    currency_id = fields.Many2one('res.currency',required=True,readonly=True)
    job_position_id = fields.Many2one('hr.job',related='employee_id.job_id',readonly=True)
    loan_amount = fields.Float(required=True,readonly=True)
    # Preserve previously stored historical columns; never recompute paid totals blindly.
    total_amount = fields.Float(readonly=True)
    balance_amount = fields.Float(readonly=True)
    total_paid_amount = fields.Float(readonly=True)
    state = fields.Selection([('draft','Draft'),('waiting_approval_1','Submitted'),('waiting_approval_2','Waiting Approval'),('approve','Approved'),('refuse','Refused'),('cancel','Canceled')],readonly=True,copy=False)

    def _legacy_blocked(self,*args,**kwargs):
        raise UserError('Historial de prestamos de empleados. Conciliacion con nomina y contabilidad pendiente; no se procesa un desembolso ni una deduccion.')

    @api.model_create_multi
    def create(self, vals_list):
        return self._legacy_blocked()

    write = unlink = action_compute_installment = action_refuse = action_submit = action_cancel = action_approve = action_double_approve = _legacy_blocked
    message_post = message_subscribe = message_unsubscribe = activity_schedule = activity_feedback = activity_unlink = _legacy_blocked
