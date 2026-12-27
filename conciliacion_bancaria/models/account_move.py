# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    es_conciliado = fields.Boolean('Conciliado')
    bank_statement_conciliation_id = fields.Many2one('conicliacion.bancaria',
        string='Conciliación bancaria', index=True, copy=False, ondelete='restrict')


class AccountMove(models.Model):
    _inherit = 'account.move'

    es_conciliado = fields.Boolean('Conciliado')
    conciliacion_id = fields.Many2one('conicliacion.bancaria', 'Conciliación')

    def _sync_statement_conciliation(self):
        # These custom flags correspond to statement review, never native
        # receivable/payable reconciliation or a journal-entry reset.
        for move in self:
            marked = move.line_ids.filtered('es_conciliado')
            owners = marked.bank_statement_conciliation_id
            legacy = marked.filtered(lambda line: not line.bank_statement_conciliation_id)
            legacy_owner = move.conciliacion_id if legacy else self.env['conicliacion.bancaria']
            owners |= legacy_owner
            move.write({'es_conciliado': bool(marked),
                        'conciliacion_id': owners[:1].id if owners else False})

    def unlink(self):
        for move in self:
            if move.es_conciliado or move.line_ids.filtered('es_conciliado'):
                raise UserError(_('Desconciliar la conciliación antes de eliminar el movimiento.'))
        return super().unlink()
