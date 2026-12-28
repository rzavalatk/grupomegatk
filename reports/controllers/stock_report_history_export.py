from odoo import http
from odoo.http import request
from werkzeug.exceptions import NotFound


class StockReportHistoryController(http.Controller):
    @http.route('/stock_report_history/export_excel', type='http', auth='user')
    def exportar_excel(self, report_id=None, **kwargs):
        try:
            rec_id = int(report_id)
        except (TypeError, ValueError):
            raise NotFound()
        report = request.env['stock.report.history'].browse(rec_id).exists()
        if not report:
            raise NotFound()
        report.check_access('read')
        action = report.exportar_excel()
        return request.redirect(action['url'])
