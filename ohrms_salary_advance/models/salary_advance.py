from math import isfinite
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class SalaryAdvance(models.Model):
    _name = 'salary.advance'
    _description = 'Adelanto de salario'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(readonly=True, copy=False, default='Adv/')
    employee_id = fields.Many2one('hr.employee', required=True, readonly=True,
        default=lambda self: self.env.user.employee_id.id)
    date = fields.Date(required=True, default=fields.Date.context_today)
    reason = fields.Text()
    currency_id = fields.Many2one('res.currency', required=True, readonly=True,
        default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', required=True, readonly=True,
        default=lambda self: self.env.company)
    advance = fields.Float(required=True)
    payment_method_id = fields.Many2one('account.journal', readonly=True)
    exceed_condition = fields.Boolean(readonly=True)
    department_id = fields.Many2one('hr.department', related='employee_id.department_id')
    state = fields.Selection([('draft','Borrador'),('submit','Enviado'),
        ('waiting_approval','Esperando aprobación'),('approve','Aprobado'),
        ('cancel','Cancelado'),('reject','Rechazado')], default='draft',
        readonly=True, tracking=True, copy=False)
    debit_id = fields.Many2one('account.account', readonly=True)
    credit_id = fields.Many2one('account.account', readonly=True)
    journal_id = fields.Many2one('account.journal', readonly=True)
    employee_contract_id = fields.Many2one('hr.version', compute='_compute_contract',
        groups='hr.group_hr_user', string='Versión contractual')

    @api.depends('employee_id','date')
    def _compute_contract(self):
        for request in self:
            request.employee_contract_id = False
            if request.employee_id and request.date:
                request.employee_contract_id = self.env['hr.version'].search([
                    ('employee_id','=',request.employee_id.id),
                    ('company_id','=',request.company_id.id),
                    ('date_version','<=',request.date),
                    ('contract_date_start','!=',False),
                    ('contract_date_start','<=',request.date),
                    '|',('contract_date_end','=',False),('contract_date_end','>=',request.date)
                ], order='date_version desc,id desc', limit=1)

    def _employee_scope(self, employee_id):
        employee=self.env['hr.employee'].browse(employee_id)
        if not employee:
            raise ValidationError(_('Seleccione empleado.'))
        if not self.env.user.has_group('hr.group_hr_user'):
            if employee != self.env.user.employee_id:
                raise AccessError(_('Solo puede solicitar su propio adelanto.'))
            employee=employee.sudo()
        else:
            employee.check_access('read')
        if employee.company_id != self.env.company or not employee.active:
            raise AccessError(_('Seleccione empleado activo de la empresa actual.'))
        return employee

    @api.model_create_multi
    def create(self, vals_list):
        prepared=[]
        permitted={'employee_id','date','reason','advance','company_id','currency_id','state'}
        for vals in vals_list:
            if set(vals)-permitted or vals.get('state','draft') != 'draft':
                raise AccessError(_('La solicitud debe iniciar como borrador, sin autorización ni datos contables.'))
            employee=self._employee_scope(vals.get('employee_id',self.env.user.employee_id.id))
            if vals.get('company_id',self.env.company.id)!=self.env.company.id or vals.get('currency_id',self.env.company.currency_id.id)!=self.env.company.currency_id.id:
                raise AccessError(_('La solicitud debe usar la empresa y moneda actuales.'))
            vals=dict(vals,employee_id=employee.id,state='draft',company_id=self.env.company.id,
                      currency_id=self.env.company.currency_id.id,exceed_condition=False,
                      payment_method_id=False,debit_id=False,credit_id=False,journal_id=False,
                      name=self.env['ir.sequence'].next_by_code('salary.advance.seq') or 'Adv/')
            prepared.append(vals)
        return super().create(prepared)

    @api.constrains('advance')
    def _check_amount(self):
        for request in self:
            if not isfinite(request.advance) or request.advance <= 0:
                raise ValidationError(_('El adelanto debe ser un monto positivo.'))

    def write(self, vals):
        self.check_access('write')
        if set(vals)-{'date','reason','advance'}:
            raise AccessError(_('Use el flujo de solicitud; no modifique empresa, empleado, estado ni datos contables.'))
        if any(r.state != 'draft' for r in self):
            raise ValidationError(_('Solo puede editar borradores.'))
        for r in self:
            r._employee_scope(r.employee_id.id)
        return super().write(vals)

    def _lock(self, manager=False):
        self.ensure_one()
        self.check_access('write')
        if manager and not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError(_('Solo RRHH autorizado puede rechazar solicitudes.'))
        employee=self._employee_scope(self.employee_id.id)
        if self.company_id != self.env.company:
            raise AccessError(_('La solicitud pertenece a otra empresa.'))
        self.env.cr.execute('SELECT id FROM salary_advance WHERE id=%s FOR UPDATE',(self.id,))
        self.env.cr.execute('SELECT id FROM hr_employee WHERE id=%s FOR UPDATE',(employee.id,))
        self.invalidate_recordset()
        return employee

    def action_submit_to_manager(self):
        employee=self._lock()
        if self.state!='draft':
            raise ValidationError(_('Solo puede enviar un borrador.'))
        self._check_amount()
        if self.currency_id != self.company_id.currency_id:
            raise ValidationError(_('Revise la moneda antes de enviar.'))
        # Monthly duplicate guard includes the year, and preserves prior approvals.
        month=self.date.replace(day=1)
        from dateutil.relativedelta import relativedelta
        if self.sudo().search_count([('employee_id','=',employee.id),('company_id','=',self.company_id.id),
                ('id','!=',self.id),('date','>=',month),('date','<',month+relativedelta(months=1)),
                ('state','in',['submit','waiting_approval','approve'])]):
            raise ValidationError(_('Existe otra solicitud activa para ese mes y año.'))
        return super(SalaryAdvance,self).write({'state':'submit'})

    def action_cancel(self):
        self._lock()
        if self.state not in ('draft','submit'):
            raise ValidationError(_('Solo puede cancelar borradores o solicitudes enviadas.'))
        return super(SalaryAdvance,self).write({'state':'cancel'})

    def action_reject(self):
        self._lock(manager=True)
        if self.state != 'submit':
            raise ValidationError(_('Solo puede rechazar solicitudes enviadas. Las anteriores requieren conciliación.'))
        return super(SalaryAdvance,self).write({'state':'reject'})

    def approve_request(self):
        self.ensure_one()
        self.check_access('read')
        raise UserError(_('Aprobación suspendida hasta validar contratos, nómina y saldos históricos.'))

    def approve_request_acc_dept(self):
        self.ensure_one()
        self.check_access('read')
        raise UserError(_('Desembolso suspendido hasta conciliar asientos históricos y reglas de nómina.'))

    def unlink(self):
        raise AccessError(_('No se permite eliminar solicitudes históricas.'))
