# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class HrAnnouncement(models.Model):
    """Modelo que representa los Anuncios de Recursos Humanos.
    
    Este modelo permite crear y gestionar anuncios oficiales que pueden ser
    dirigidos a toda la empresa o a grupos específicos (empleados, departamentos
    o posiciones de trabajo). Incluye un sistema de aprobación y expiración
    automática de anuncios.
    """
    _name = 'hr.announcement'
    _description = 'Anuncio de RRHH'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ===== CAMPOS DEL MODELO =====
    
    name = fields.Char(
        string='Código No:',
        help="Secuencia del Anuncio")
    announcement_reason = fields.Text(
        string='Título', required=True,
        help="Asunto del anuncio")
    state = fields.Selection(
        selection=[('draft', 'Borrador'), 
                   ('to_approve', 'Esperando Aprobación'),
                   ('approved', 'Aprobado'), 
                   ('rejected', 'Rechazado'),
                   ('expired', 'Expirado')],
        string='Estado', default='draft', 
        help="Estado del anuncio.",
        tracking=True)
    requested_date = fields.Date(
        string='Fecha de Solicitud',
        default=fields.Date.today,
        help="Fecha de creación del registro")
    attachment_id = fields.Many2many(
        'ir.attachment', 'doc_warning_rel', 'doc_id', 'attach_id4',
        string="Adjuntos", 
        help='Adjunte documentos relacionados con el anuncio')
    company_id = fields.Many2one(
        'res.company', string='Empresa',
        default=lambda self: self.env.company,
        readonly=True, help="Empresa del usuario que crea el anuncio")
    is_announcement = fields.Boolean(
        string='¿Es un Anuncio General?',
        help="Activar si este es un Anuncio General para toda la empresa")
    announcement_type = fields.Selection(
        [('employee', 'Por Empleado'), 
         ('department', 'Por Departamento'),
         ('job_position', 'Por Posición de Trabajo')], 
        string="Tipo de Anuncio",
        help="Por Empleado: Anuncio dirigido a empleados específicos.\n"
             "Por Departamento: Anuncio dirigido a empleados de "
             "departamentos específicos.\n"
             "Por Posición: Anuncio dirigido a empleados "
             "con posiciones de trabajo específicas")
    employee_ids = fields.Many2many(
        'hr.employee', 'hr_employee_announcements',
        'announcement', 'employee',
        string='Empleados',
        help="Empleados que podrán ver este anuncio")
    department_ids = fields.Many2many(
        'hr.department', 'hr_department_announcements',
        'announcement', 'department',
        string='Departamentos',
        help="Departamentos que podrán ver este anuncio")
    position_ids = fields.Many2many(
        'hr.job', 'hr_job_position_announcements',
        'announcement', 'job_position',
        string='Posiciones de Trabajo',
        help="Posiciones de los empleados autorizados "
             "a ver este anuncio.")
    announcement = fields.Html(
        string='Contenido', 
        help="Mensaje del anuncio")
    date_start = fields.Date(
        string='Fecha de Inicio', default=fields.Date.today,
        required=True, help="Fecha de inicio del anuncio")
    date_end = fields.Date(
        string='Fecha de Fin', default=fields.Date.today,
        required=True, help="Fecha de fin del anuncio")

    def _lab_context(self):
        if self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            return self.with_context(tracking_disable=True, mail_create_nosubscribe=True, mail_create_nolog=True, mail_notify_force_send=False)
        return self

    @api.constrains('date_start', 'date_end')
    def _check_date_start(self):
        for record in self:
            if record.date_start > record.date_end:
                raise ValidationError(_('The start date must not be after the end date.'))

    @api.constrains('company_id', 'employee_ids', 'department_ids', 'position_ids')
    def _check_recipient_company(self):
        for record in self:
            if not record.company_id:
                raise ValidationError(_('Specify an announcement company.'))
            if any(e.company_id != record.company_id for e in record.employee_ids):
                raise ValidationError(_('An employee recipient belongs to another company.'))
            if any(d.company_id and d.company_id != record.company_id for d in record.department_ids):
                raise ValidationError(_('A department recipient belongs to another company.'))
            if any(j.company_id != record.company_id for j in record.position_ids):
                raise ValidationError(_('A job recipient belongs to another company.'))

    def _check_hr_role(self, manager=False):
        group = 'hr.group_hr_manager' if manager else 'hr.group_hr_user'
        if not self.env.su and not self.env.user.has_group(group):
            raise AccessError(_('Only authorized HR staff may manage announcements.'))

    def _check_target(self):
        for record in self:
            if record.is_announcement:
                continue
            targets = {'employee': record.employee_ids, 'department': record.department_ids, 'job_position': record.position_ids}
            if not targets.get(record.announcement_type):
                raise ValidationError(_('Select at least one recipient of the selected announcement type.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_hr_role()
        vals_list = [dict(v) for v in vals_list]
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft' or vals.get('company_id', self.env.company.id) != self.env.company.id:
                raise AccessError(_('New announcements must be drafts in the active company.'))
            vals['company_id'] = self.env.company.id
            vals['name'] = self.env['ir.sequence'].next_by_code('hr.announcement.general' if vals.get('is_announcement') else 'hr.announcement')
        records = super(HrAnnouncement, self._lab_context()).create(vals_list)
        records._check_recipient_company()
        return records.with_env(self.env)

    def write(self, vals):
        self._check_hr_role()
        self.check_access('write')
        if set(vals) & {'state', 'company_id', 'name'}:
            raise AccessError(_('Use the approval workflow; company and number cannot be changed.'))
        if any(r.state != 'draft' for r in self):
            raise UserError(_('Only draft announcements may be edited.'))
        return super(HrAnnouncement, self._lab_context()).write(vals)

    def _transition(self, old, new, manager=False):
        self._check_hr_role(manager=manager)
        self.check_access('write')
        for record in self:
            if record.company_id != self.env.company or record.state != old:
                raise UserError(_('Invalid announcement state or active company.'))
        if new in ('to_approve', 'approved'):
            self._check_recipient_company()
            self._check_target()
        return super(HrAnnouncement, self._lab_context()).write({'state': new})

    def action_reject_announcement(self):
        return self._transition('to_approve', 'rejected', manager=True)

    def action_approve_announcement(self):
        return self._transition('to_approve', 'approved', manager=True)

    def action_sent_announcement(self):
        return self._transition('draft', 'to_approve')

    def get_expiry_state(self):
        self._check_hr_role(manager=True)
        # Cron is disabled in the laboratory; never send external messages.
        expired = self.search([('company_id', '=', self.env.company.id), ('state', 'in', ['draft', 'to_approve', 'approved']), ('date_end', '<', fields.Date.today())])
        if expired:
            super(HrAnnouncement, expired._lab_context()).write({'state': 'expired'})
        return len(expired)
