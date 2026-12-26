# -*- coding: utf-8 -*-
from odoo import models, fields, api


class Account(models.Model):
	_inherit = 'account.account'
	
	analytic_id = fields.Many2one("account.analytic.account", string="Cuenta Analitica",)

class AccountMove(models.Model):
	_inherit = "account.move.line"

	@api.model_create_multi
	def create(self, vals_list):
		# Keep analytic optional: read exactly the native global enablement setting.
		# Never search the administrator-only transient settings model on account.move.line creation.
		analytic_group = self.env.ref('analytic.group_analytic_accounting').sudo()
		employee_group = self.env.ref('base.group_user').sudo()
		# Identical to Odoo res.config.settings group field default_get semantics.
		acti = analytic_group in employee_group.all_implied_ids

		if acti:
			for vals in vals_list:
				account_id = vals.get('account_id')
				if account_id:
					account = self.env['account.account'].browse(account_id)
					has_analytic = vals.get('analytic_distribution') or vals.get('analytic_account_id')
					if not has_analytic and account.analytic_id:
						if 'analytic_distribution' in self._fields:
							vals['analytic_distribution'] = {account.analytic_id.id: 100.0}
						elif 'analytic_account_id' in self._fields:
							vals['analytic_account_id'] = account.analytic_id.id
		return super(AccountMove, self).create(vals_list)
	




