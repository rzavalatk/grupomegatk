from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError


class HrPermisos(models.Model):
    _name = 'hr.employee.permisos'
    _order = 'id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Historial de permisos'

    name = fields.Char('Permiso', copy=False)
    fecha_inicio = fields.Datetime(string='Desde: ', required=True)
    fecha_inicio_txt = fields.Char(string='Desde')
    fecha_fin = fields.Datetime(string='Hasta: ', required=True)
    fecha_fin_txt = fields.Char(string='Hasta')
    cargo = fields.Selection([('vaciones', 'Vacaciones'), ('deduccion', 'Dedución de sueldo'), ('sincargo', 'Sin cargo'), (
        'incapacidad', 'Incapacidad')], default='vaciones', copy=False, required=True, tracking=True)
    reporto = fields.Selection([('anticipado', 'Anticipado'), ('llamada', 'Llamada'), ('mensaje', 'Mensaje'), (
        'noreporto', 'No reporto')], default='anticipado', copy=False, required=True, tracking=True)
    employe_id = fields.Many2one('hr.employee', string='Solicitante',
                                 required=True, tracking=True)
    cubierto_employe_id = fields.Many2one(
        'hr.employee', string='Ausencia cubierta', copy=False,)
    justificacion = fields.Text('Motivo', copy=False)
    state = fields.Selection([('draft', 'Borrador'), ('pendiente', 'Pendiente'), ('aprobado', 'Aprobado'), ('denegado',
                             'Denegado'), ('cancelado', 'Cancelado')], string="Estado", default='draft', copy=False, tracking=True)
    dias = fields.Integer(string='Días', default=0)
    horas = fields.Integer(string='Horas', default=0)
    minutos = fields.Integer(string='Minutos', default=0)
    department_id = fields.Integer(string="Departamento")
    sequence_id = fields.Many2one('ir.sequence', "Prestamo")
    por_empresa = fields.Boolean('Por Empresa:', default=False)
    hora_prueba = fields.Datetime('Hora')


    # Historical owner must be established from evidence; never infer it from a
    # transferred employee's current company, or default it to the active company.
    company_id = fields.Many2one('res.company', readonly=True, index=True)

    def _guard_legacy(self):
        raise UserError(_('Use Ausencias nativas. El historial de permisos requiere conciliación por empresa; no se modifica ningún saldo.'))

    @api.model_create_multi
    def create(self, vals_list):
        return self._guard_legacy()

    def write(self, vals):
        return self._guard_legacy()

    def unlink(self):
        return self._guard_legacy()

    def solicitar(self):
        return self._guard_legacy()

    def aprobar(self, tipo='personal'):
        return self._guard_legacy()

    def rechazar(self):
        return self._guard_legacy()

    def cancelar(self):
        return self._guard_legacy()

    def back_draft(self):
        return self._guard_legacy()

    @api.model
    def vacaciones_por_ley(self):
        # An old scheduled action must not recreate allocations, send mail, or
        # rewrite any employee vacation balance during upgrade.
        return False
