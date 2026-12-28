import re
from collections import defaultdict
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError, UserError


def valid_hour(value):
    return isinstance(value, str) and bool(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]',value))


class ModuleEmployees(models.Model):
    _inherit = 'hr.employee'
    marking_ids = fields.One2many('hr.employee.markings','employee', string='Marcaciones',groups='hr.group_hr_user,base.group_system')


class ModuleMarkings(models.Model):
    _name = 'hr.employee.markings'
    _description = 'Marcaciones registradas'
    _order = 'date desc, hour, id'

    name = fields.Char(compute='_name_employee')
    employee = fields.Many2one('hr.employee', string='Empleado')
    date = fields.Date(string='Fecha')
    hour = fields.Char(string='Hora')

    @api.depends('employee.name')
    def _name_employee(self):
        for rec in self:
            rec.name = rec.employee.name

    @api.model
    def _validate_explicit(self, employee, date, hour):
        if not (employee and date and valid_hour(hour)):
            raise ValidationError(_('Indique empleado, fecha y hora real HH:MM:SS.'))
        emp = self.env['hr.employee'].browse(employee).exists()
        if not emp or emp.company_id != self.env.company:
            raise AccessError(_('El empleado debe pertenecer a la empresa activa.'))
        emp.check_access('read')

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        for vals in vals_list:
            self._validate_explicit(vals.get('employee'),vals.get('date'),vals.get('hour'))
        return super().create(vals_list)

    def write(self, vals):
        self.check_access('write')
        for rec in self:
            if {'employee','date','hour'} & vals.keys():
                self._validate_explicit(vals.get('employee',rec.employee.id),vals.get('date',rec.date),vals.get('hour',rec.hour))
        return super().write(vals)

    @api.model
    def _observations(self,start,end):
        self.check_access('read')
        if not start or not end or end < start or (end-start).days > 366:
            raise ValidationError(_('Indique fechas en un intervalo maximo de 367 dias.'))
        records=self.search([('date','>=',start),('date','<=',end)])
        groups=defaultdict(list)
        for rec in records:
            groups[(rec.employee.id,rec.employee.name,rec.date)].append(rec.hour)
        result=[]
        for (eid,name,day), hours in sorted(groups.items(),key=lambda item:(item[0][2],item[0][0])):
            valid=sorted(set(h for h in hours if valid_hour(h) and h != '00:00:00'))
            ambiguity=any(not valid_hour(h) or h == '00:00:00' for h in hours)
            result.append({'employee':name,'date':str(day),'first':valid[0] if valid else '',
                'last':valid[-1] if len(valid)>1 else '', 'distinct':len(valid),
                'review':ambiguity or len(valid)<2})
        return result

    @api.model
    def open_generate_camaron_cuatrero(self):
        self.check_access('read')
        return {'name':'Revision de marcaciones','type':'ir.actions.act_window','res_model':'camaro.cuatrero','view_mode':'form','target':'new'}

    @api.model
    def open_wizard(self):
        raise UserError(_('Ingrese solo marcaciones reales y verificadas. No se crean registros vacios.'))

    @api.model
    def csv_download(self,filter=None):
        self.check_access('read')
        if not self.env.user.has_group('base.group_allow_export'):
            raise AccessError(_('No tiene permiso de exportacion.'))
        records=self.search(filter or [])
        return [{'Empleado':r.employee.name,'Fecha':str(r.date),'Hora':r.hour} for r in records]
