from odoo import http
from odoo.http import request


class LenkaMobileController(http.Controller):

    def _service(self):
        return request.env['lenka.mobile.service']

    @http.route('/lenka/mobile/v1/dashboard', type='jsonrpc', auth='bearer', bearer_scope='rpc', methods=['POST'], csrf=False)
    def dashboard(self, **kwargs):
        return self._service().get_my_dashboard()

    @http.route('/lenka/mobile/v1/operations', type='jsonrpc', auth='bearer', bearer_scope='rpc', methods=['POST'], csrf=False)
    def operations(self, **kwargs):
        return self._service().get_my_operations()

    @http.route('/lenka/mobile/v1/operations/<int:operation_id>', type='jsonrpc', auth='bearer', bearer_scope='rpc', methods=['POST'], csrf=False)
    def operation_detail(self, operation_id, **kwargs):
        return self._service().get_my_operation_detail(operation_id)

    @http.route('/lenka/mobile/v1/investments', type='jsonrpc', auth='bearer', bearer_scope='rpc', methods=['POST'], csrf=False)
    def investments(self, **kwargs):
        return self._service().get_my_investments()

    @http.route('/lenka/mobile/v1/investments/<int:investment_id>', type='jsonrpc', auth='bearer', bearer_scope='rpc', methods=['POST'], csrf=False)
    def investment_detail(self, investment_id, **kwargs):
        return self._service().get_my_investment_detail(investment_id)

    @http.route('/lenka/mobile/v1/statements', type='jsonrpc', auth='bearer', bearer_scope='rpc', methods=['POST'], csrf=False)
    def statements(self, **kwargs):
        return self._service().get_my_statements()
