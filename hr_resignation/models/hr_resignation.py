from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class HrResignation(models.Model):
    _name = 'hr.resignation'
    _description = 'Renuncia de RRHH'
    _inherit = 'mail.thread'
    _rec_name = 'employee_id'

    name = fields.Char(string='Referencia', copy=False, readonly=True, index=True, default=lambda self: _('Nuevo'))
    employee_id = fields.Many2one('hr.employee', string='Empleado', required=True,
        default=lambda self: self.env.user.employee_id.id)
    department_id = fields.Many2one('hr.department', string='Departamento', related='employee_id.department_id')
    resign_confirm_date = fields.Date(string='Fecha de Confirmación', tracking=True, readonly=True)
    approved_revealing_date = fields.Date(string='Último Día Aprobado del Empleado', tracking=True, readonly=True)
    joined_date = fields.Date(string='Fecha de Ingreso', readonly=True)
    expected_revealing_date = fields.Date(string='Último Día del Empleado', required=True)
    reason = fields.Text(string='Motivo', required=True)
    notice_period = fields.Char(string='Período de Preaviso', readonly=True)
    state = fields.Selection([('draft','Borrador'),('confirm','Confirmado'),
        ('approved','Aprobado'),('cancel','Rechazado')], default='draft', tracking=True, readonly=True, copy=False)
    resignation_type = fields.Selection([('resigned','Renuncia Normal'),('fired','Despido por la empresa')],
        default='resigned', required=True)
    change_employee = fields.Boolean(compute='_compute_change_employee')
    employee_contract = fields.Char(string='Contrato', readonly=True)

    @api.depends_context('uid')
    def _compute_change_employee(self):
        self.change_employee = self.env.user.has_group('hr.group_hr_user')

    def _employee_scope(self, employee_id):
        employee = self.env['hr.employee'].browse(employee_id)
        if not employee:
            raise ValidationError(_('Seleccione empleado.'))
        if not self.env.user.has_group('hr.group_hr_user'):
            # Only the authenticated user's employee record may be inspected.
            if employee != self.env.user.employee_id:
                raise AccessError(_('Solo puede presentar su propia solicitud.'))
            employee = employee.sudo()
        else:
            employee.check_access('read')
        if employee.company_id != self.env.company or not employee.active:
            raise AccessError(_('Seleccione un empleado activo de la empresa actual.'))
        return employee

    def _contract_snapshot(self, employee):
        # Use the selected employee's native contract history; no contract
        # access is granted to ordinary users. Only these three metadata values
        # are copied into the authorized own request.
        versions = employee.env['hr.version'].search([
            ('employee_id','=',employee.id),('company_id','=',self.env.company.id),
            ('contract_date_start','!=',False)], order='date_version desc,id desc')
        today = fields.Date.context_today(self)
        running = versions.filtered(lambda v: v.date_version <= today and
            v.contract_date_start <= today and (not v.contract_date_end or v.contract_date_end >= today))[:1]
        return {'joined_date': min(versions.mapped('contract_date_start'),default=False),
                'notice_period': str(running.notice_days) if running else False,
                'employee_contract': running.display_name if running else False}

    @api.model_create_multi
    def create(self, vals_list):
        prepared=[]
        for vals in vals_list:
            if vals.get('state','draft') != 'draft' or vals.get('resign_confirm_date') or vals.get('approved_revealing_date'):
                raise AccessError(_('La solicitud debe iniciar como borrador.'))
            employee=self._employee_scope(vals.get('employee_id',self.env.user.employee_id.id))
            if not self.env.user.has_group('hr.group_hr_user') and vals.get('resignation_type','resigned') != 'resigned':
                raise AccessError(_('El empleado solo puede solicitar su renuncia.'))
            # Explicit defaults prevent RPC context from injecting an approval,
            # confirmation date or involuntary termination into a new request.
            vals=dict(vals,employee_id=employee.id,state='draft',
                      resign_confirm_date=False,approved_revealing_date=False,
                      resignation_type=vals.get('resignation_type','resigned'))
            vals.update(self._contract_snapshot(employee))
            vals['name']=self.env['ir.sequence'].next_by_code('hr.resignation') or _('Nuevo')
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        self.check_access('write')
        protected={'state','employee_id','name','joined_date','notice_period','employee_contract',
            'resign_confirm_date','approved_revealing_date'}
        if set(vals) & protected:
            raise AccessError(_('Use el flujo de la solicitud para modificar estos campos.'))
        editable={'expected_revealing_date','reason','resignation_type'}
        if set(vals) & editable and any(r.state != 'draft' for r in self):
            raise ValidationError(_('Solo puede editar solicitudes en borrador.'))
        if 'resignation_type' in vals and not self.env.user.has_group('hr.group_hr_user') and vals['resignation_type'] != 'resigned':
            raise AccessError(_('El empleado solo puede solicitar su renuncia.'))
        return super().write(vals)

    def _lock(self, manager=False):
        self.ensure_one()
        self.check_access('write')
        if manager and not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError(_('Solo el gerente de RRHH puede aprobar o rechazar.'))
        employee=self._employee_scope(self.employee_id.id)
        self.env.cr.execute('SELECT id FROM hr_resignation WHERE id=%s FOR UPDATE',(self.id,))
        self.env.cr.execute('SELECT id FROM hr_employee WHERE id=%s FOR UPDATE',(employee.id,))
        self.invalidate_recordset()
        return employee

    def action_confirm_resignation(self):
        employee=self._lock()
        if self.state != 'draft':
            raise ValidationError(_('Solo puede confirmar un borrador.'))
        snapshot=self._contract_snapshot(employee)
        if not snapshot['joined_date'] or self.expected_revealing_date <= snapshot['joined_date']:
            raise ValidationError(_('Revise la fecha de ingreso y salida.'))
        duplicate=self.search_count([('employee_id','=',employee.id),('id','!=',self.id),
            ('state','in',['confirm','approved'])])
        if duplicate:
            raise ValidationError(_('Existe otra solicitud confirmada o aprobada.'))
        snapshot.update(state='confirm',resign_confirm_date=fields.Date.context_today(self))
        super(HrResignation,self).write(snapshot)
        return True

    def action_cancel_resignation(self):
        self._lock()
        if self.state != 'draft':
            raise ValidationError(_('Solo puede cancelar un borrador.'))
        super(HrResignation,self).write({'state':'cancel'})
        return True

    def action_reject_resignation(self):
        self._lock(manager=True)
        if self.state != 'confirm':
            raise ValidationError(_('Solo puede rechazar solicitudes confirmadas.'))
        super(HrResignation,self).write({'state':'cancel'})
        return True

    def action_reset_to_draft(self):
        self._lock(manager=True)
        if self.state != 'cancel':
            raise ValidationError(_('Solo puede reabrir una solicitud rechazada.'))
        super(HrResignation,self).write({'state':'draft','resign_confirm_date':False,'approved_revealing_date':False})
        return True

    def action_approve_resignation(self):
        employee=self._lock(manager=True)
        if self.state != 'confirm' or not self.resign_confirm_date:
            raise ValidationError(_('Confirme primero la solicitud.'))
        snapshot=self._contract_snapshot(employee)
        if not snapshot['employee_contract'] or not snapshot['joined_date']:
            raise ValidationError(_('Revise el contrato vigente antes de aprobar.'))
        notice=int(snapshot['notice_period'] or 0)
        date=max(self.expected_revealing_date,self.resign_confirm_date+timedelta(days=max(0,notice)))
        # Approval is the HR request decision, not a termination operation.
        # Actual departure and user access require separate native HR review.
        snapshot.update(state='approved',approved_revealing_date=date)
        super(HrResignation,self).write(snapshot)
        return True

    def update_employee_status(self):
        # Legacy automation must never terminate employees or global accounts.
        return False
