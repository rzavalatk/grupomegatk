# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import api, fields, models, _

GENDER_SELECTION = [('male', 'Masculino'),
                    ('female', 'Femenino'),
                    ('other', 'Otro')]


class HrEmployee(models.Model):
    """Modelo extendido de empleado con información adicional.

    Agrega campos relacionados con información personal, familiar y documentos
    de identificación del empleado. Incluye funcionalidades para el cálculo
    automático de la fecha de ingreso y notificaciones de vencimiento de documentos.
    """
    _inherit = 'hr.employee'

    # ===== CAMPOS ADICIONALES =====

    personal_mobile = fields.Char(string='Móvil', related='private_phone',
                                  help="Número de móvil personal del empleado", store=True, groups="hr.group_hr_user")
    joining_date = fields.Date(compute='_compute_joining_date',
                               string='Fecha de Ingreso', store=True, groups='hr.group_hr_user',
                               help="Fecha de ingreso del empleado calculada a partir de la"
                                    " fecha de inicio del contrato")
    id_expiry_date = fields.Date(help='Fecha de vencimiento del documento de Identificación',
                                 string='Fecha de Vencimiento',groups='hr.group_hr_user')
    passport_expiry_date = fields.Date(help='Fecha de vencimiento del Pasaporte',
                                       string='Fecha de Vencimiento',groups='hr.group_hr_user')
    identification_attachment_ids = fields.Many2many(
        'ir.attachment', 'id_attachment_rel',
        'id_ref', 'attach_ref', string="Adjunto",
        help='Adjunte la copia del documento de Identificación',groups='hr.group_hr_user')
    # Alias legacy para compatibilidad con vistas antiguas que usan "id_attachment_id"
    id_attachment_id = fields.Many2many(
        'ir.attachment',
        string="Adjunto",
        related='identification_attachment_ids',
        readonly=False,
        help='Campo legado, use identification_attachment_ids.',groups='hr.group_hr_user')
    passport_attachment_ids = fields.Many2many(
        'ir.attachment',
        'passport_attachment_rel',
        'passport_ref', 'attach_ref1', string="Adjunto",
        help='Adjunte la copia del Pasaporte',groups='hr.group_hr_user')
    # Alias legacy para compatibilidad con vistas antiguas que usan "passport_attachment_id"
    passport_attachment_id = fields.Many2many(
        'ir.attachment',
        string="Adjunto",
        related='passport_attachment_ids',
        readonly=False,
        help='Campo legado, use passport_attachment_ids.',groups='hr.group_hr_user')
    family_info_ids = fields.One2many(
        'hr.employee.family', 'employee_id',
        string='Familia',
        help='Información Familiar',groups='hr.group_hr_user')
    # Alias legacy para compatibilidad con vistas antiguas que usan "fam_ids"
    fam_ids = fields.One2many(
        'hr.employee.family', 'employee_id',
        string='Familia',
        help='Campo legado, use family_info_ids.',groups='hr.group_hr_user')

    # ===== MÉTODOS COMPUTADOS =====

    @api.depends('version_ids.contract_date_start','version_ids.active')
    def _compute_joining_date(self):
        for employee in self:
            starts=employee.version_ids.filtered('active').mapped('contract_date_start')
            employee.joining_date=min(d for d in starts if d) if any(starts) else False

    # ===== MÉTODOS ONCHANGE =====

    @api.onchange('spouse_complete_name', 'spouse_birthdate')
    def _onchange_spouse_complete_name(self):
        """Llena automáticamente el campo family_info_ids con información del cónyuge.

        Crea automáticamente un registro de familiar asociado al empleado cuando
        se completa el nombre o fecha de nacimiento del cónyuge.
        """
        relation = self.env.ref('hr_employee_updation.employee_relationship')
        if self.spouse_complete_name and self.spouse_birthdate:
            spouse=self.family_info_ids.filtered(lambda child:child.relation_id==relation)[:1]
            if spouse:
                spouse.member_name=self.spouse_complete_name
                spouse.birth_date=self.spouse_birthdate
            else:
                self.family_info_ids += self.env['hr.employee.family'].new({
                    'member_name':self.spouse_complete_name,'relation_id':relation.id,
                    'birth_date':self.spouse_birthdate})

    # ===== MÉTODOS DE NEGOCIO =====

    def expiry_mail_reminder(self):
        """Envía recordatorios por correo sobre vencimiento de documentos.

        Envía notificaciones automáticas a los empleados cuando sus documentos
        de identificación o pasaporte están próximos a vencer:
        - ID: 14 días antes del vencimiento
        - Pasaporte: 180 días (6 meses) antes del vencimiento

        Este método es llamado típicamente por una tarea programada (cron).
        """
        # The lab never sends mail, even if this method is accidentally called.
        if self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            return False
        from markupsafe import escape
        current_date=fields.Date.context_today(self)+timedelta(days=1)
        employees=self.search(['|',('id_expiry_date','!=',False),('passport_expiry_date','!=',False)])
        for employee in employees:
            if not employee.work_email:
                continue
            for label,expires,days in [('Documento de identificación',employee.id_expiry_date,14),
                                        ('Pasaporte',employee.passport_expiry_date,180)]:
                if expires and current_date>=expires-timedelta(days=days):
                    self.env['mail.mail'].sudo().create({
                        'subject':_('%s próximo a vencer') % label,
                        'author_id':self.env.user.partner_id.id,
                        'body_html':'Hola %s,<br>%s vence el %s.' % (escape(employee.name),escape(label),expires),
                        'email_to':employee.work_email,
                    }).send()

    def document_view(self):
        """Alias legacy para compatibilidad con botones antiguos."""
        return self.action_document_view()
