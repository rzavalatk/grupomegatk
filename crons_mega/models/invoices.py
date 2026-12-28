from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def _megatk_due_domain(self, due_mode, day=None):
        if not (self.env.user.has_group('account.group_account_manager') or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Solo contabilidad autorizada puede consultar los candidatos.'))
        self.check_access('read')
        day=fields.Date.to_date(day) if day else fields.Date.context_today(self)
        domain=[('company_id','=',self.env.company.id),('state','=','posted'),('move_type','=','out_invoice'),
                ('amount_residual','>',0),('payment_state','in',['not_paid','partial']),('invoice_date_due','!=',False)]
        if 'x_supplier' in self._fields:
            domain.append(('x_supplier','=',False))
        if due_mode=='upcoming':
            domain.append(('invoice_date_due','=',day+timedelta(days=5)))
        elif due_mode=='overdue':
            domain.append(('invoice_date_due','<',day))
        else:
            raise UserError(_('Modo de consulta invalido.'))
        return domain

    @api.model
    def action_megatk_due_preview(self, due_mode='upcoming'):
        domain=self._megatk_due_domain(due_mode)
        return {'name':'Candidatos a recordatorio (sin envio)','type':'ir.actions.act_window','res_model':'account.move','view_mode':'list,form','target':'current','domain':domain,'context':{'default_move_type':'out_invoice','create':False,'edit':False}}

    def notify_due_invoices(self):
        raise UserError(_('Envio automatico desactivado hasta validar politicas y destinatarios.'))

    def notify_date_due_invoices(self):
        raise UserError(_('Envio automatico desactivado hasta validar politicas y destinatarios.'))
