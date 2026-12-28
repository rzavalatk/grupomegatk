# -*- coding: utf-8 -*-
from datetime import timedelta
from markupsafe import Markup
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class HrEmployeeDocument(models.Model):
    """Modelo de Documentos de Empleados con Gestión de Vencimientos.
    
    Gestiona documentos relacionados con empleados y proporciona un sistema
    completo de notificaciones de vencimiento con múltiples estrategias:
    - Notificación única en la fecha de vencimiento
    - Notificación días antes del vencimiento
    - Notificaciones diarias hasta el vencimiento
    - Notificaciones en y después del vencimiento
    
    Ejemplos de documentos gestionados:
    - Pasaportes, licencias de conducir
    - Certificaciones profesionales
    - Permisos de trabajo
    - Contratos y acuerdos
    """
    _name = 'hr.employee.document'
    _description = 'Documentos de Empleados de RRHH'

    # ===== CAMPOS BÁSICOS =====
    
    name = fields.Char(string='Número de Documento', required=True, copy=False,
                       help='Puede ingresar el número de su documento.')
    description = fields.Text(string='Descripción', copy=False,
                              help="Descripción del documento.")
    expiry_date = fields.Date(string='Fecha de Vencimiento', copy=False,
                              help="Fecha de vencimiento del documento.")
    employee_ref_id = fields.Many2one('hr.employee', invisible=1,
                                      copy=False,
                                      help='Especifique el nombre del empleado.')
    doc_attachment_ids = fields.Many2many('ir.attachment',
                                          'doc_attach_rel',
                                          'doc_id', 'attach_id3',
                                          string="Adjunto",
                                          help='Puede adjuntar la copia de su'
                                               ' documento', copy=False)
    issue_date = fields.Date(string='Fecha de Emisión', default=fields.Date.context_today,
                             help="Fecha de emisión", copy=False)
    document_type_id = fields.Many2one('document.type',
                                       string="Tipo de Documento",
                                       help="Tipo del documento.")
    
    # ===== CONFIGURACIÓN DE NOTIFICACIONES =====
    
    before_days = fields.Integer(string="Días",
                                 help="Cuántos días antes para recibir "
                                      "el correo de notificación.")
    notification_type = fields.Selection([
        ('single', 'Notificación en fecha de vencimiento'),
        ('multi', 'Notificación días antes'),
        ('everyday', 'Todos los días hasta vencimiento'),
        ('everyday_after', 'Notificación en y después del vencimiento')
    ], string='Tipo de Notificación',
        help="Seleccione el tipo de notificación de vencimiento de documentos.")

    def _is_expiry_notification_day(self, today=None):
        self.ensure_one()
        today = today or fields.Date.context_today(self)
        expiry = self.expiry_date
        if not expiry:
            return False
        before = timedelta(days=max(self.before_days, 0))
        if self.notification_type == 'single':
            return today == expiry
        if self.notification_type == 'multi':
            return today in (expiry - before, expiry)
        if self.notification_type == 'everyday':
            return expiry - before <= today <= expiry
        if self.notification_type == 'everyday_after':
            return expiry <= today <= expiry + before
        return today == expiry - timedelta(days=7)

    def mail_reminder(self):
        # The authorized synthetic lab must never create or send actual email.
        if self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            return False
        if not self.env.su and not self.env.user.has_group('hr.group_hr_manager'):
            raise AccessError(_('Only HR managers may run document reminders.'))
        for record in self.search([('expiry_date', '!=', False), ('employee_ref_id.active', '=', True)]):
            employee = record.employee_ref_id
            if not employee.work_email or not record._is_expiry_notification_day():
                continue
            # Do not disclose document numbers in email subject or body.
            body = Markup('Hello %s,<br>A document in your HR file expires on %s. Please review it with HR.') % (employee.name, str(record.expiry_date))
            self.env['mail.mail'].create({'subject': _('HR document expiry reminder'),
                'author_id': self.env.user.partner_id.id, 'body_html': body,
                'email_to': employee.work_email}).send()
        return True

    # ===== MÉTODOS DE VALIDACIÓN =====
    
    @api.constrains('expiry_date')
    def _check_expiry_date(self):
        """Valida que la fecha de vencimiento no esté en el pasado.
        
        Este método es llamado automáticamente como restricción cada vez que
        el campo 'expiry_date' de un registro 'hr.employee.document' es modificado.
        Previene la creación o actualización de documentos con fechas ya vencidas.
        
        Raises:
            UserError: Si la fecha de vencimiento es anterior a la fecha actual
        """
        for rec in self:
            if rec.expiry_date:
                exp_date = fields.Date.from_string(rec.expiry_date)
                if exp_date < fields.Date.context_today(rec):
                    raise UserError(_('Su Documento Ya Está Vencido.'))
