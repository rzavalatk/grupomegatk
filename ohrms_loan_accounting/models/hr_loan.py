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
from datetime import date
from odoo import fields,models


class HrLoanAcc(models.Model):
    _inherit = 'hr.loan'
    employee_account_id = fields.Many2one('account.account',string='Loan Account',readonly=True,groups='hr.group_hr_manager,account.group_account_user')
    treasury_account_id = fields.Many2one('account.account',string='Treasury Account',readonly=True,groups='hr.group_hr_manager,account.group_account_user')
    journal_id = fields.Many2one('account.journal',readonly=True,groups='hr.group_hr_manager,account.group_account_user')
