from odoo import api, fields, models, tools, _
from odoo.exceptions import UserError


class EmployeeBroadFactor(models.Model):
    _name = "hr.employee.broad.factor"
    _description = "Historic broad factor (not enabled)"
    _auto = False

    name=fields.Char()
    no_of_occurrence=fields.Integer()
    no_of_days=fields.Integer()
    broad_factor=fields.Integer()
    company_id=fields.Many2one('res.company',readonly=True)

    def init(self):
        # No actual personnel scoring from legacy raw SQL or unverified leave definitions.
        # This view is an empty schema shim; historical policy and metadata require review.
        tools.drop_view_if_exists(self.env.cr,self._table)
        self.env.cr.execute("""CREATE VIEW hr_employee_broad_factor AS
            SELECT e.id,e.name,0::integer AS no_of_occurrence,0::integer AS no_of_days,
                   0::integer AS broad_factor,e.company_id
            FROM hr_employee e WHERE false""")


class ReportFactorAmplio(models.AbstractModel):
    _name='report.hrms_dashboard.report_broadfactor'
    _description='Guarded historical broad-factor report'

    @api.model
    def _get_report_values(self, docids=None, data=None):
        raise UserError(_("Reporte historico sin habilitar; requiere validar reglas y permisos de ausencias."))

    @api.model
    def get_report_values(self, docids=None, data=None):
        return self._get_report_values(docids,data)
