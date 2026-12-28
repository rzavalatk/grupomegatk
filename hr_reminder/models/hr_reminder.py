# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import api, models, fields, _
from odoo.exceptions import ValidationError


class HrReminder(models.Model):
    """Modelo de Recordatorios de RRHH.
    
    Permite crear recordatorios configurables basados en fechas de modelos
    de Recursos Humanos. Los recordatorios pueden configurarse para aparecer:
    - Hoy (hoy mismo)
    - Por período (rango de fechas)
    - Por fecha específica (con días de anticipación)
    
    Los recordatorios aparecen en la barra superior del sistema (systray)
    y pueden tener fechas de expiración opcionales.
    """
    _name = 'hr.reminder'
    _description = "Recordatorio de RRHH"

    # ===== CAMPOS BÁSICOS =====
    
    name = fields.Char(string='Título', required=True,
                       help="Título del recordatorio")
    model_id = fields.Many2one('ir.model', help="Elija el nombre del modelo",
                               string="Modelo", required=True,
                               ondelete='cascade',
                               domain="[('model', 'like','hr')]")
    field_id = fields.Many2one('ir.model.fields', string='Campo',
                               help="Elija el campo de fecha",
                               domain="[('model_id', '=',model_id),"
                                      "('ttype', 'in', ['datetime','date'])]"
                               , required=True, ondelete='cascade')
    
    # ===== CONFIGURACIÓN DE BÚSQUEDA =====
    
    search_by = fields.Selection([('today', 'Hoy'),
                                  ('set_period', 'Establecer Período'),
                                  ('set_date', 'Establecer Fecha'), ],
                                 required=True, string="Buscar Por",
                                 help="Buscar por el campo especificado")
    days_before = fields.Integer(string='Recordar antes',
                                 help="Número de días antes de que se muestre "
                                      "el recordatorio")
    
    # ===== CAMPOS DE FECHA =====
    
    date_set = fields.Date(string='Seleccionar Fecha',
                           help="Seleccione la fecha del recordatorio")
    date_from = fields.Date(string="Fecha de Inicio",
                            help="Fecha de inicio para mostrar el recordatorio")
    date_to = fields.Date(string="Fecha Final",
                          help="Fecha final para dejar de mostrar el recordatorio")
    expiry_date = fields.Date(string="Fecha de Expiración del Recordatorio",
                              help="Fecha de expiración para que caduque el recordatorio")
    
    # ===== OTROS CAMPOS =====
    
    company_id = fields.Many2one('res.company', string='Compañía',
                                 required=True, help="Compañía del registro",
                                 default=lambda self: self.env.company)


    @api.constrains('model_id', 'field_id', 'search_by', 'date_from', 'date_to', 'date_set', 'days_before')
    def _check_reminder_configuration(self):
        for reminder in self:
            if (not reminder.model_id.model.startswith('hr.') or reminder.field_id.model_id != reminder.model_id
                    or reminder.field_id.ttype not in ('date', 'datetime')):
                raise ValidationError(_('Select a date field belonging to an HR model.'))
            if reminder.search_by == 'set_period' and (not reminder.date_from or not reminder.date_to or reminder.date_from > reminder.date_to):
                raise ValidationError(_('Select a valid date range.'))
            if reminder.search_by == 'set_date' and (not reminder.date_set or reminder.days_before < 0):
                raise ValidationError(_('Select a date and a nonnegative reminder period.'))

    def _active_reminders(self):
        if not self.env.user._is_internal() or not self.env.user.has_group('hr.group_hr_user'):
            return self.browse()
        today = fields.Date.context_today(self)
        reminders = self.search([('company_id', '=', self.env.company.id)])
        return reminders.filtered(lambda r: (
            r.search_by == 'today' or
            (not r.expiry_date or today <= r.expiry_date) and (
                r.search_by == 'set_period' and r.date_from and r.date_to and r.date_from <= today <= r.date_to
                or r.search_by == 'set_date' and r.date_set and today >= r.date_set - timedelta(days=r.days_before)
            )
        ))

    def _active_reminder_payload(self, reminder_id):
        try:
            reminder_id = int(reminder_id)
        except (TypeError, ValueError):
            return []
        reminder = self._active_reminders().filtered(lambda r: r.id == reminder_id)
        if not reminder:
            return []
        if (not reminder.model_id.model.startswith('hr.') or reminder.field_id.model_id != reminder.model_id
                or reminder.field_id.ttype not in ('date', 'datetime')):
            return []
        today = fields.Date.context_today(self)
        return [reminder.model_id.model, reminder.field_id.name, reminder.search_by,
                reminder.date_set, reminder.date_from, reminder.date_to, reminder.id, today,
                reminder.field_id.ttype, reminder.days_before,
                reminder.date_set - timedelta(days=reminder.days_before) if reminder.date_set else False]
