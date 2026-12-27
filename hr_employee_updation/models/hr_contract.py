# -*- coding: utf-8 -*-
from odoo import fields,models


class HrContract(models.Model):
    _inherit='hr.version'

    def _default_notice_days(self):
        config=self.env['ir.config_parameter'].sudo()
        return config.get_int('hr_employee_updation.no_of_days',0) if config.get_bool('hr_employee_updation.notice_period',False) else 0

    notice_days=fields.Integer(string='Período de Preaviso',default=_default_notice_days,
                              groups='hr.group_hr_manager')
