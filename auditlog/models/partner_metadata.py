from contextvars import ContextVar
from odoo import api, fields, models

EMITTING = ContextVar('auditlog_partner_emitting', default=False)


class ResCompany(models.Model):
    _inherit = 'res.company'
    audit_partner_metadata_enabled = fields.Boolean(default=False, groups='base.group_system', copy=False)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _audit_scope(self):
        if not self.env.registry.ready or EMITTING.get():
            return {}
        return {r.id:r.sudo().company_id.id for r in self if r.id and isinstance(r.id,int)}

    def _audit_partner_event(self, operation, scope):
        if not scope or EMITTING.get():
            return
        token=EMITTING.set(True)
        try:
            self.env['auditlog.log']._record_partner_metadata(self,operation,scope)
        finally:
            EMITTING.reset(token)

    @api.model_create_multi
    def create(self, vals_list):
        records=super().create(vals_list)
        records._audit_partner_event('create',records._audit_scope())
        return records

    def write(self, vals):
        scope=self._audit_scope()
        result=super().write(vals)
        after=self._audit_scope()
        self._audit_partner_event('write',{rid:cid or after.get(rid) for rid,cid in scope.items()})
        return result

    def unlink(self):
        scope=self._audit_scope()
        result=super().unlink()
        self._audit_partner_event('unlink',scope)
        return result

    def read(self, fields=None, load='_classic_read', **kwargs):
        result=super().read(fields,load=load,**kwargs)
        self._audit_partner_event('read',self._audit_scope())
        return result

    def export_data(self, fields_to_export):
        result=super().export_data(fields_to_export)
        self._audit_partner_event('export_data',self._audit_scope())
        return result
