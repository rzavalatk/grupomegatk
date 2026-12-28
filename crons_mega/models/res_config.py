from odoo.exceptions import UserError
# -*- coding: utf-8 -*-

from odoo import models, fields, api


class CierreConfig(models.Model):
    _name = 'account.cierre.config'
    _description = 'Configuracion de cierre diario'

    company_id = fields.Many2one(
        'res.company',
        string='Compania',
        required=True,
        default=lambda self: self.env.company.id,
    )
    journal_ids = fields.Many2many(
        'account.journal',
        'crons_mega_cfg_journal_rel',
        'config_id',
        'journal_id',
        string='Diarios de cierre',
    )
    account_ids_cron_mega = fields.Many2many(
        'account.account',
        'crons_mega_cfg_account_rel',
        'config_id',
        'account_id',
        string='Cuentas CXC para cierre',
    )
    marca_ids = fields.Many2many(
        'product.marca',
        'crons_mega_cfg_marca_rel',
        'config_id',
        'marca_id',
        string='Marcas',
    )

    _sql_constraints = [
        (
            'crons_mega_unique_company_config',
            'unique(company_id)',
            'Solo puede existir una configuracion de cierre por compania.',
        )
    ]

    @api.model
    def _normalize_company_id(self, company):
        if hasattr(company, 'id'):
            return company.id
        if company:
            return int(company)
        return self.env.company.id

    @api.model
    def _get_config(self, company):
        self.check_access("read")
        company_id = self._normalize_company_id(company)
        if company_id != self.env.company.id:
            raise UserError("Seleccione la empresa correspondiente.")
        return self.search([("company_id","=",company_id)],limit=1)

    @api.model
    def get_journal_ids(self, company=None):
        config = self._get_config(company)
        return config.journal_ids.ids if config else []

    @api.model
    def get_account_ids(self, company=None):
        config = self._get_config(company)
        return config.account_ids_cron_mega.ids if config else []

    @api.model
    def get_marca_ids(self, company=None):
        config = self._get_config(company)
        return config.marca_ids.ids if config else []


class Settings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Compatibilidad con codigo legado que aun consulte este modelo.
    journal_ids = fields.Many2many(
        'account.journal',
        'crons_mega_config_journal_rel',
        'config_id',
        'journal_id',
        string='Diarios de cierre',
    )
    account_ids_cron_mega = fields.Many2many(
        'account.account',
        'crons_mega_config_account_rel',
        'config_id',
        'account_id',
        string='Cuentas Cxc para cierre',
    )
    marca_ids = fields.Many2many(
        'product.marca',
        'crons_mega_config_marca_rel',
        'config_id',
        'marca_id',
        string='Marcas',
    )

    def _company_id_from_input(self, company):
        if hasattr(company, 'id'):
            return company.id
        if company:
            return int(company)
        return self.env.company.id

    def get_values_journal_ids(self, company):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def get_values_account_ids_cron_mega(self, company):
        raise UserError("Accion anterior en pausa hasta validar las reglas y los destinatarios. Consulte los registros historicos o la vista previa.")

    def get_values(self):
        return super().get_values()

    def set_values(self):
        return super().set_values()

