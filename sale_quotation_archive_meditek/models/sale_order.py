from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


ARCHIVE_GROUP = 'sale_quotation_archive_meditek.group_quotation_archiver'
PROTECTED_METADATA = {'quotation_archive_uid', 'quotation_archive_date'}


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    active = fields.Boolean(default=True, index=True, tracking=True)
    quotation_archive_uid = fields.Many2one(
        'res.users', string='Último archivado por', readonly=True, copy=False)
    quotation_archive_date = fields.Datetime(
        string='Fecha del último archivado', readonly=True, copy=False)

    def _check_archive_scope(self):
        if self.env.su or not self.env.user.has_group(ARCHIVE_GROUP):
            raise AccessError(_('El archivado requiere el rol de cotizaciones MEDITEK y un usuario autenticado sin sudo.'))
        self.check_access('write')
        for order in self:
            if order.company_id.id != 9 or 9 not in self.env.companies.ids:
                raise AccessError(_('Solo se pueden archivar o restaurar cotizaciones de MEDITEK (9).'))
            if order.state not in ('draft', 'sent'):
                raise UserError(_('Solo se permiten cotizaciones en borrador o enviadas. No se cambia el estado comercial.'))
            if order.invoice_ids or ('picking_ids' in order._fields and order.picking_ids):
                raise UserError(_('No se pueden archivar cotizaciones vinculadas a facturas o entregas.'))

    @api.model_create_multi
    def create(self, vals_list):
        safe_values = []
        for vals in vals_list:
            if vals.get('active', True) is not True or PROTECTED_METADATA.intersection(vals):
                raise AccessError(_('Las cotizaciones se crean activas; el archivado y su autor se registran mediante la acción autorizada.'))
            # Explicit server defaults also neutralize forged default_* RPC context.
            safe_values.append(dict(vals, active=True, quotation_archive_uid=False,
                                    quotation_archive_date=False))
        return super().create(safe_values)

    def _lock_archive_rows(self):
        if self:
            self.env.cr.execute('SELECT id FROM sale_order WHERE id IN %s ORDER BY id FOR UPDATE', (tuple(self.ids),))
            self.invalidate_recordset(['active', 'state', 'company_id', 'invoice_ids'])

    def write(self, vals):
        if PROTECTED_METADATA.intersection(vals):
            raise AccessError(_('El autor y la fecha de archivado los establece el servidor.'))
        if 'active' in vals:
            if set(vals) != {'active'} or type(vals['active']) is not bool:
                raise UserError(_('Archivar o restaurar debe ser una operación independiente con un valor booleano.'))
            # Check rights before locking, then refresh after concurrent state changes.
            self._check_archive_scope()
            if not self:
                return True
            self._lock_archive_rows()
            self._check_archive_scope()
            changed = self.filtered(lambda order: order.active != vals['active'])
            if not changed:
                return True
            changes = {'active': vals['active']}
            if not vals['active']:
                changes.update(quotation_archive_uid=self.env.uid,
                               quotation_archive_date=fields.Datetime.now())
            # Preserve all native/custom write hooks and native tracking; never sudo.
            return super(SaleOrder, changed).write(changes)
        # Serialize business edits as well: a confirmation waiting behind an
        # archive must re-check active after it acquires the same row lock.
        self.check_access('write')
        self._lock_archive_rows()
        if any(not order.active for order in self):
            raise UserError(_('Restaure la cotización antes de modificarla o confirmarla.'))
        return super().write(vals)

    def action_archive(self):
        return self.write({'active': False})

    def action_unarchive(self):
        return self.write({'active': True})

    def toggle_active(self):
        # Validate the whole selection before any mutation; do not mix directions.
        self._check_archive_scope()
        if len(set(self.mapped('active'))) > 1:
            raise UserError(_('Seleccione solo cotizaciones activas o solo archivadas.'))
        return self.write({'active': not self[0].active}) if self else True

    def unlink(self):
        self.check_access('unlink')
        self._lock_archive_rows()
        if any(not order.active for order in self):
            raise UserError(_('Una cotización archivada se conserva. Restáurela antes de aplicar las reglas habituales de eliminación.'))
        return super().unlink()

    def copy(self, default=None):
        defaults = dict(default or {})
        defaults['active'] = True
        return super().copy(defaults)
