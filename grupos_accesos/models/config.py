# -*- coding: utf-8 -*-
from json import dumps, loads
from odoo import Command, models, fields, api, _
from odoo.exceptions import AccessError, ValidationError

_VENDOR_PARAM = 'grupos_accesos.usuarios_vendedores_sin_change_comercial'


class User(models.Model):
    _inherit = 'res.users'
    config_id = fields.Many2one('res.users')


class Settings(models.TransientModel):
    _inherit = 'res.config.settings'
    usuarios_vendedores = fields.Many2many('res.users', 'config_id', string='Usuarios')

    @api.model
    def _configured_vendor_ids(self):
        raw = self.env['ir.config_parameter'].sudo().get_str(_VENDOR_PARAM, '[]') or '[]'
        try:
            values = loads(raw)
        except (ValueError, TypeError) as exc:
            raise ValidationError(_('Revise la lista de usuarios restringidos en configuración.')) from exc
        if not isinstance(values, list) or any(type(i) is not int or i <= 0 for i in values):
            raise ValidationError(_('Revise la lista de usuarios restringidos en configuración.'))
        return values

    @api.model
    def get_usuarios_vendedores(self):
        return self._configured_vendor_ids()

    @api.model
    def get_values(self):
        result = super().get_values()
        result['usuarios_vendedores'] = [Command.set(self._configured_vendor_ids())]
        return result

    def set_values(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(_('Solo administración puede cambiar los usuarios restringidos.'))
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_str(_VENDOR_PARAM, dumps(self.usuarios_vendedores.ids))
