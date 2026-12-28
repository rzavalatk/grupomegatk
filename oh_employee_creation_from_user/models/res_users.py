from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class ResCompany(models.Model):
    _inherit = 'res.company'

    megatk_auto_create_employee = fields.Boolean(
        string='Crear empleado al crear usuario interno',
        default=False, groups='base.group_system',
        help='Activar solo después de revisar los usuarios y empleados existentes de esta empresa.')


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model_create_multi
    def create(self, vals_list):
        # Native Odoo 20 owns employee_id; never replace its company-specific compute.
        # The legacy automatic feature is explicitly opt-in per company.
        company = self.env.company
        Employee = self.env['hr.employee']
        actor_allowed = self.env.su or (
            self.env.user.has_group('base.group_system') and Employee.has_access('create'))
        for vals in vals_list:
            if vals.get('create_employee_id'):
                target = Employee.browse(vals['create_employee_id']).exists()
                if not target or target.company_id != company or target.user_id:
                    raise AccessError(_('Seleccione un empleado sin usuario de la empresa actual.'))
        users = super().create(vals_list)
        # Never create employee records for external accounts or in a different company.
        for user, vals in zip(users, vals_list):
            explicit = vals.get('create_employee') or vals.get('create_employee_id')
            if explicit and (user.share or company not in user.company_ids):
                raise AccessError(_('Solo usuarios internos de la empresa actual pueden vincularse a empleados.'))
        if not actor_allowed or not company.sudo().megatk_auto_create_employee:
            return users
        for user, vals in zip(users, vals_list):
            if user.share or user.company_id != company or company not in user.company_ids:
                continue
            if 'create_employee' in vals or vals.get('create_employee_id'):
                continue
            if Employee.with_context(active_test=False).search_count([
                ('user_id', '=', user.id), ('company_id', '=', company.id)
            ]):
                continue
            Employee.create({
                'name': user.name, 'company_id': company.id,
                **Employee._sync_user(user),
            })
        return users
