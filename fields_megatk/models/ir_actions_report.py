from odoo import api, models


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    _LEGACY_CRM_TECHNICAL_REPORTS = frozenset({
        'fields_megatk.ingreso_print_view',
        'fields_megatk.visita_print_view',
        'fields_megatk.entrega_equipo_print_view',
    })

    def _check_legacy_crm_report_access(self, report_ref, record_ids):
        if not record_ids:
            return
        report = self._get_report(report_ref)
        if report.model == 'crm.lead' and report.report_name in self._LEGACY_CRM_TECHNICAL_REPORTS:
            # Report metadata is obtained by Odoo in sudo mode. The underlying
            # lead must still pass the caller's ordinary read ACL and rules,
            # including company restrictions, before any template or PDF cache.
            # Do not borrow the report record's sudo environment.
            self.env['crm.lead'].browse(record_ids).check_access('read')

    @api.model
    def _render_qweb_html(self, report_ref, docids, data=None):
        self._check_legacy_crm_report_access(report_ref, docids)
        return super()._render_qweb_html(report_ref, docids, data=data)

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        self._check_legacy_crm_report_access(report_ref, res_ids)
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    @api.model
    def _render_qweb_text(self, report_ref, docids, data=None):
        self._check_legacy_crm_report_access(report_ref, docids)
        return super()._render_qweb_text(report_ref, docids, data=data)
