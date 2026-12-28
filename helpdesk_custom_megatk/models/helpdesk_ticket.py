from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    x_is_technical_area = fields.Boolean(
        related="team_id.x_is_technical_area", store=True, readonly=True,
    )
    x_tecnico_diagnostico = fields.Text(string="Diagnostico tecnico")
    x_tecnico_solucion = fields.Text(string="Solucion aplicada")

    def _megatk_verify_technical_print(self):
        self.check_access("read")
        if any(ticket.company_id != self.env.company for ticket in self):
            raise AccessError(_("El documento pertenece a otra empresa."))
        if not self or any(not ticket.x_is_technical_area for ticket in self):
            raise UserError(_("Solo se permiten documentos de soporte tecnico."))
        # Existing Studio fields and per-company terms must be verified on a
        # separately authorized historical rehearsal. Never synthesize them.
        raise UserError(_("Constancia tecnica pendiente de validar campos Studio y condiciones de la empresa."))

    def action_print_orden_ingreso(self):
        self._megatk_verify_technical_print()

    def action_print_visita_tecnica(self):
        self._megatk_verify_technical_print()

    def action_print_entrega_equipo(self):
        self._megatk_verify_technical_print()


class ReportIntake(models.AbstractModel):
    _name = "report.helpdesk_custom_megatk.helpdesk_ticket_orden_ingreso_template"
    _table = "hd_megatk_report_intake"
    _description = "Guarded technical intake report"

    def _get_report_values(self, docids, data=None):
        self.env["helpdesk.ticket"].browse(docids)._megatk_verify_technical_print()


class ReportVisit(models.AbstractModel):
    _name = "report.helpdesk_custom_megatk.helpdesk_ticket_visita_tecnica_template"
    _table = "hd_megatk_report_visit"
    _description = "Guarded technical visit report"

    def _get_report_values(self, docids, data=None):
        self.env["helpdesk.ticket"].browse(docids)._megatk_verify_technical_print()


class ReportDelivery(models.AbstractModel):
    _name = "report.helpdesk_custom_megatk.helpdesk_ticket_entrega_equipo_template"
    _table = "hd_megatk_report_delivery"
    _description = "Guarded technical delivery report"

    def _get_report_values(self, docids, data=None):
        self.env["helpdesk.ticket"].browse(docids)._megatk_verify_technical_print()
