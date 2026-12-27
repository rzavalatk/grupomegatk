# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
import logging
_logger = logging.getLogger(__name__)

class ContractType(models.Model):
    _name = 'hr.contract.type'
    _description = 'Contract Type'
    _order = 'sequence, id'

    name = fields.Char(string='Tipo de contrato', required=True, help="Nombre")
    sequence = fields.Integer(help="Indica la secuencia de visualización de una lista de contratos.", default=10)

class ContractInherit(models.Model):
    _inherit = 'hr.version'

    # Native Odoo 20 employee versions own contract data. Preserve the legacy
    # category and values explicitly, without assigning a default to old records.
    type_id = fields.Many2one('hr.contract.type', string='Categoria de empleado',
                              groups='hr.group_hr_manager')
    bank = fields.Char(string='Banco', groups='hr.group_hr_manager')
    account_number = fields.Char(string='Cuenta bancaria', groups='hr.group_hr_manager')
    account_type = fields.Selection([('ahorro','Ahorro'),('corriente','Corriente')],
        string='Tipo de cuenta bancaria', groups='hr.group_hr_manager')
    salary_type = fields.Selection([('mensual','Mensual'),('quincenal','Quincenal')],
        string='Tipo de salario', groups='hr.group_hr_manager')
    pay_type = fields.Selection([('efectivo','Efectivo'),('cheque','Cheque'),('transferencia','Transferencia bancaria')],
        string='Tipo de pago', groups='hr.group_hr_manager')
    # currency_id is supplied by native hr.version as the company's currency.
    #beneficios adicionales
    health = fields.Boolean(string="Seguro de salud", help="Seguro de salud", groups='hr.group_hr_manager')
    pension = fields.Boolean(string="Seguro de pension", help="Seguro de pension", groups='hr.group_hr_manager')
    vacation = fields.Boolean(string="Vacaciones", help="Vacaciones", groups='hr.group_hr_manager')
    Bonuses = fields.Boolean(string="Bonificaciones", help="Bonificaciones", groups='hr.group_hr_manager')
    Commissions = fields.Boolean(string="Comisiones", help="Comisiones", groups='hr.group_hr_manager')
    viaticos = fields.Boolean(string="Viáticos", help="Viaticos", groups='hr.group_hr_manager')
    #DEDUCCIONES
    social_security = fields.Boolean('Pago de seguro social', groups='hr.group_hr_manager')
    social_security_pay = fields.Float('Monto a pagar de seguro social', groups='hr.group_hr_manager')
    loans = fields.Boolean('Pago de prestamos', groups='hr.group_hr_manager')
    loans_pay = fields.Float('Monto a pagar de prestamos', groups='hr.group_hr_manager')
    pensions = fields.Boolean('Pago de pensiones', groups='hr.group_hr_manager')
    pensions_pay = fields.Float('Monto a pagar de pensiones', groups='hr.group_hr_manager')
    #PRESTACIONES
    vacation_pay = fields.Boolean('Pago de vacaciones', groups='hr.group_hr_manager')
    vacation_amount = fields.Float('Monto a pagar de vacaciones', groups='hr.group_hr_manager')
    aguinaldo = fields.Boolean('Pago de aguinaldo', groups='hr.group_hr_manager')
    aguinaldo_amount = fields.Float('Total a pagar de aguinaldo', groups='hr.group_hr_manager')
    catorceavo = fields.Boolean('pago de 14avo', groups='hr.group_hr_manager')
    catorceavo_amount = fields.Float('Total a pagar de 14avo', groups='hr.group_hr_manager')
    # Acuerdos Adicionales
    telework_modality = fields.Boolean(string="Modalidad de Teletrabajo", groups='hr.group_hr_manager')
    telework_days = fields.Many2many(
        'telework.days',
        string="Jornadas de Teletrabajo",
        help="Seleccione los días que el empleado teletrabajará.", groups="hr.group_hr_manager",
    )
    flexible_schedule = fields.Boolean(string="Horario flexible", groups='hr.group_hr_manager')

    @api.constrains('telework_modality', 'telework_days')
    def _check_telework_days(self):
        for record in self:
            if record.telework_modality and not record.telework_days:
                raise ValidationError("Debes seleccionar al menos un día de teletrabajo cuando la Modalidad de Teletrabajo esté habilitada.")

    @api.onchange('health')
    def _onchange_health(self):
        self.social_security = self.health

    @api.onchange('pension')
    def _onchange_pension(self):
        self.pensions = self.pension

    @api.onchange('vacation')
    def _onchange_vacation(self):
        self.vacation_pay = self.vacation

    def validate_deductions(self):
        self.ensure_one()
        deductions = [
            ('social_security', 'El seguro social debe ser mayor a 0', self.social_security_pay),
            ('loans', 'Los prestamos deben ser mayor a 0', self.loans_pay),
            ('pensions', 'Las pensiones deben ser mayor a 0', self.pensions_pay),
            ('vacation_pay', 'El pago de vacaciones debe ser mayor a 0', self.vacation_amount),
            ('aguinaldo', 'El pago de aguinaldo debe ser mayor a 0', self.aguinaldo_amount),
            ('catorceavo', 'El pago de 14avo debe ser mayor a 0', self.catorceavo_amount),
        ]
        for field, message, value in deductions:
            if getattr(self, field) and value <= 0:
                raise UserError(_(message))


class TeleworkDays(models.Model):
    _name = 'telework.days'
    _description = 'Dias de teletrabajo'

    name = fields.Char(string="Dia", required=True)
