from odoo import fields, models, _
from odoo.exceptions import UserError


class HrLeave(models.Model):
    _inherit = 'hr.leave'

    datetm_from = fields.Datetime(readonly=True)
    datetm_to = fields.Datetime(readonly=True)
    cubierto_employee_id = fields.Many2one('hr.employee', string='Ausencia cubierta histórica', copy=False, readonly=True, groups='hr.group_hr_user')
    reporto = fields.Selection([('anticipado','Anticipado'),('llamada','Llamada'),('mensaje','Mensaje'),('noreporto','No reportó')], default='anticipado', readonly=True, copy=False)
    justificacion = fields.Text(string='Motivo histórico', copy=False, readonly=True)
    formulario_entregado = fields.Boolean(copy=False, readonly=True)
    dias = fields.Integer(string='Días históricos', readonly=True)
    horas = fields.Integer(string='Horas históricas', readonly=True)
    minutos = fields.Integer(string='Minutos históricos', readonly=True)
    dias_empleado = fields.Integer(related='employee_id.permisos_dias', compute_sudo=False, groups='hr.group_hr_user')
    horas_empleado = fields.Integer(related='employee_id.permisos_horas', compute_sudo=False, groups='hr.group_hr_user')
    minutos_empleado = fields.Integer(related='employee_id.permisos_minutos', compute_sudo=False, groups='hr.group_hr_user')

    request_hour_from_1 = fields.Selection([
            ('6', '6:00 AM'), ('6.25', '6:15 AM'), ('6.5', '6:30 AM'), ('6.75', '6:45 AM'),
            ('7', '7:00 AM'), ('7.25', '7:15 AM'), ('7.5', '7:30 AM'), ('7.75', '7:45 AM'),
            ('8', '8:00 AM'), ('8.25', '8:15 AM'), ('8.5', '8:30 AM'), ('8.75', '8:45 AM'),
            ('9', '9:00 AM'), ('9.25', '9:15 AM'), ('9.5', '9:30 AM'), ('9.75', '9:45 AM'),
            ('10', '10:00 AM'), ('10.25', '10:15 AM'), ('10.5', '10:30 AM'), ('10.75', '10:45 AM'),
            ('11', '11:00 AM'), ('11.25', '11:15 AM'), ('11.5', '11:30 AM'), ('11.75', '11:45 AM'),
            ('12', '12:00 PM'), ('12.25', '12:15 PM'), ('12.5', '12:30 PM'), ('12.75', '12:45 PM'),
            ('13', '1:00 PM'), ('13.25', '1:15 PM'), ('13.5', '1:30 PM'), ('13.75', '1:45 PM'),
            ('14', '2:00 PM'), ('14.25', '2:15 PM'), ('14.5', '2:30 PM'), ('14.75', '2:45 PM'),
            ('15', '3:00 PM'), ('15.25', '3:15 PM'), ('15.5', '3:30 PM'), ('15.75', '3:45 PM'),
            ('16', '4:00 PM'), ('16.25', '4:15 PM'), ('16.5', '4:30 PM'), ('16.75', '4:45 PM'),
            ('17', '5:00 PM'), ('17.25', '5:15 PM'), ('17.5', '5:30 PM'), ('17.75', '5:45 PM'),
            ('18', '6:00 PM')
        ],
        string='Hour from',
        readonly=True,
    )



    request_hour_to_1 = fields.Selection([
        ('6', '6:00 AM'), ('6.25', '6:15 AM'), ('6.5', '6:30 AM'), ('6.75', '6:45 AM'),
        ('7', '7:00 AM'), ('7.25', '7:15 AM'), ('7.5', '7:30 AM'), ('7.75', '7:45 AM'),
        ('8', '8:00 AM'), ('8.25', '8:15 AM'), ('8.5', '8:30 AM'), ('8.75', '8:45 AM'),
        ('9', '9:00 AM'), ('9.25', '9:15 AM'), ('9.5', '9:30 AM'), ('9.75', '9:45 AM'),
        ('10', '10:00 AM'), ('10.25', '10:15 AM'), ('10.5', '10:30 AM'), ('10.75', '10:45 AM'),
        ('11', '11:00 AM'), ('11.25', '11:15 AM'), ('11.5', '11:30 AM'), ('11.75', '11:45 AM'),
        ('12', '12:00 PM'), ('12.25', '12:15 PM'), ('12.5', '12:30 PM'), ('12.75', '12:45 PM'),
        ('13', '1:00 PM'), ('13.25', '1:15 PM'), ('13.5', '1:30 PM'), ('13.75', '1:45 PM'),
        ('14', '2:00 PM'), ('14.25', '2:15 PM'), ('14.5', '2:30 PM'), ('14.75', '2:45 PM'),
        ('15', '3:00 PM'), ('15.25', '3:15 PM'), ('15.5', '3:30 PM'), ('15.75', '3:45 PM'),
        ('16', '4:00 PM'), ('16.25', '4:15 PM'), ('16.5', '4:30 PM'), ('16.75', '4:45 PM'),
        ('17', '5:00 PM'), ('17.25', '5:15 PM'), ('17.5', '5:30 PM'), ('17.75', '5:45 PM'),
        ('18', '6:00 PM')
    ], string='Hour to', readonly=True,)


    # Legacy calculated balance stored in Odoo 18; do not recalculate it.
    number_of_days_display = fields.Float(string='Días calculados históricos', readonly=True)
    # Native Odoo 20 leave type, duration, allocation and workflow are not overridden.

    def write(self, vals):
        if {'datetm_from','datetm_to','cubierto_employee_id','reporto','justificacion','formulario_entregado',
                'dias','horas','minutos','request_hour_from_1','request_hour_to_1','number_of_days_display'} & vals.keys():
            raise UserError(_('Los campos históricos del permiso requieren conciliación.'))
        return super().write(vals)
