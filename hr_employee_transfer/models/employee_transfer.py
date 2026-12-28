from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class EmployeeTransfer(models.Model):
    _name = 'employee.transfer'
    _description = 'Transferencia de Empleados'
    _order = 'id desc'

    def _default_responsible_employee_id(self):
        return self.env['hr.employee'].search([('user_id', '=', self.env.uid), ('company_id', '=', self.env.company.id)], limit=1)

    name = fields.Char(string='Nombre', copy=False, default=lambda self: _('Nuevo'), readonly=True)
    employee_id = fields.Many2one('hr.employee', string='Empleado', required=True)
    old_employee_id = fields.Many2one('hr.employee', string='Empleado Anterior', readonly=True, copy=False)
    transfer_date = fields.Date(string='Fecha', default=fields.Date.context_today, required=True)
    transfer_company_id = fields.Many2one('res.company', string='Transferir A', copy=False, required=True)
    state = fields.Selection([('draft', 'Nuevo'), ('transfer', 'Transferido'), ('cancel', 'Cancelado'), ('done', 'Finalizado')], readonly=True, copy=False, default='draft')
    company_id = fields.Many2one('res.company', string='Empresa', related='employee_id.company_id')
    source_company_id = fields.Many2one('res.company', string='Empresa Origen', compute='_compute_source_company', store=True, readonly=True)
    note = fields.Text(string='Notas Internas')
    transferred = fields.Boolean(string='Transferido', compute='_compute_transferred')
    responsible_employee_id = fields.Many2one('hr.employee', string='Responsable', default=_default_responsible_employee_id, readonly=True)

    @api.depends('employee_id.company_id', 'old_employee_id.company_id')
    def _compute_source_company(self):
        for transfer in self:
            transfer.source_company_id = (transfer.old_employee_id or transfer.employee_id).company_id

    @api.depends('old_employee_id', 'transfer_company_id')
    @api.depends_context('company', 'uid')
    def _compute_transferred(self):
        for transfer in self:
            transfer.transferred = not transfer.old_employee_id and transfer.transfer_company_id == self.env.company

    def _check_manager(self):
        if not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError(_('Only HR managers may manage transfers.'))

    def _check_scope(self):
        for transfer in self:
            source = transfer.source_company_id
            destination = transfer.transfer_company_id
            if not source or not destination or source == destination:
                raise UserError(_('Select different source and destination companies.'))
            if not (source | destination) <= self.env.companies:
                raise AccessError(_('Both companies must be selected and authorized.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_manager()
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft' or vals.get('old_employee_id') or vals.get('source_company_id'):
                raise AccessError(_('Transfers must start as a draft.'))
            employee = self.env['hr.employee'].browse(vals.get('employee_id'))
            employee.check_access('read')
            if not employee.active or employee.company_id != self.env.company:
                raise AccessError(_('Choose an active employee at the current source company.'))
            vals['name'] = _('Transferencia: %s', employee.name)
        records = super().create(vals_list)
        records._check_scope()
        return records

    def write(self, vals):
        self._check_manager()
        self.check_access('write')
        if set(vals) & {'state', 'old_employee_id', 'source_company_id', 'company_id'}:
            raise AccessError(_('Use the transfer workflow to change protected fields.'))
        if set(vals) & {'employee_id', 'transfer_company_id', 'transfer_date'} and any(t.state != 'draft' for t in self):
            raise UserError(_('Only draft transfers may change employee, destination or date.'))
        if 'employee_id' in vals:
            employee = self.env['hr.employee'].browse(vals['employee_id'])
            employee.check_access('read')
            if not employee.active or employee.company_id != self.env.company:
                raise AccessError(_('Choose an active employee from the current source company.'))
            vals = dict(vals, name=_('Transferencia: %s', employee.name))
        result = super().write(vals)
        self._check_scope()
        return result

    def _lock_workflow(self):
        self.ensure_one()
        self._check_manager()
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM employee_transfer WHERE id=%s FOR UPDATE', (self.id,))
        self.invalidate_recordset()
        self._check_scope()

    def action_transfer(self):
        self._lock_workflow()
        if self.state != 'draft' or self.env.company != self.source_company_id or not self.employee_id.active:
            raise UserError(_('Confirm a draft at its active source company.'))
        super(EmployeeTransfer, self).write({'state': 'transfer'})
        return True

    def action_receive_employee(self):
        self._lock_workflow()
        if self.state != 'transfer' or self.old_employee_id or self.env.company != self.transfer_company_id:
            raise UserError(_('Receive a pending transfer once at its destination.'))
        source = self.employee_id.with_company(self.source_company_id)
        # Never elevate permissions; serialize distinct transfer requests for the same employee.
        source.check_access('write')
        self.env.cr.execute('SELECT id FROM hr_employee WHERE id=%s FOR UPDATE', (source.id,))
        source.invalidate_recordset()
        source.resource_id.invalidate_recordset(['active'])
        if not source.active or self.transfer_date != fields.Date.context_today(self):
            raise UserError(_('Receive active employees on the effective transfer date; review other dates manually.'))
        cut = self.transfer_date - timedelta(days=1)
        versions = self.env['hr.version'].with_company(self.source_company_id).search([('employee_id', '=', source.id), ('contract_date_start', '!=', False)])
        if any(v.contract_date_start >= self.transfer_date or (v.date_version >= self.transfer_date and (not v.contract_date_end or v.contract_date_end >= self.transfer_date)) for v in versions):
            raise UserError(_('Review same-day or future source contracts before receiving.'))
        values = source.read(['name', 'private_email', 'gender', 'identification_id', 'passport_id'])[0]
        values.pop('id')
        values.update(company_id=self.transfer_company_id.id, date_version=self.transfer_date)
        new_emp = self.env['hr.employee'].with_company(self.transfer_company_id).create(values)
        open_versions = versions.filtered(lambda v: not v.contract_date_end or v.contract_date_end > cut)
        for start in set(open_versions.mapped('contract_date_start')):
            open_versions.filtered(lambda v: v.contract_date_start == start)[:1].write({'contract_date_end': cut})
        source.write({'active': False})
        super(EmployeeTransfer, self).write({'old_employee_id': source.id, 'employee_id': new_emp.id})
        return {'type': 'ir.actions.act_window', 'name': _('Contrato'), 'res_model': 'hr.employee', 'res_id': new_emp.id, 'view_mode': 'form', 'target': 'current'}

    def action_complete_transfer(self):
        self._lock_workflow()
        if self.state != 'transfer' or not self.old_employee_id or self.env.company != self.transfer_company_id:
            raise UserError(_('Receive the employee at the destination first.'))
        versions = self.env['hr.version'].search([('employee_id', '=', self.employee_id.id), ('company_id', '=', self.transfer_company_id.id), ('contract_date_start', '=', self.transfer_date)])
        if not versions:
            raise UserError(_('Set up the new contract with the effective transfer date first.'))
        versions.write({'emp_transfer': self.id})
        super(EmployeeTransfer, self).write({'state': 'done'})
        return True

    def cancel_transfer(self):
        self._lock_workflow()
        if self.env.company != self.source_company_id or self.state != 'transfer' or self.old_employee_id:
            raise UserError(_('Only an unreceived transfer may be cancelled at the source.'))
        super(EmployeeTransfer, self).write({'state': 'cancel'})
        return True
