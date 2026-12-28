from odoo import api, models, _
from odoo.exceptions import UserError


class HrLeave(models.Model):
    _inherit = 'hr.leave'

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        # A gateway can invoke this as a service user. From, author_id,
        # header strings and custom_values are not proof of employee identity.
        # Keep historical leave requests and native authenticated UI intact.
        raise UserError(_('Las solicitudes nuevas deben ingresarse en Ausencias con el usuario autenticado o mediante revision autorizada de RRHH.'))
