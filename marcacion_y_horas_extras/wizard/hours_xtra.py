from odoo import api, fields, models, _
from odoo.exceptions import UserError, AccessError


class WizarCamaronCuatrero(models.TransientModel):
    _name = 'camaro.cuatrero'
    _description = 'Revision de marcaciones registradas'
    date_init = fields.Date('Fecha inicial',required=True)
    date_end = fields.Date('Fecha final',required=True)
    tipo_reporte = fields.Selection([('1','Revision de registros'),('2','Revision de registros (legado)')],default='1')
    result = fields.Text('Observaciones',readonly=True)
    company_id = fields.Many2one('res.company',readonly=True,default=lambda self:self.env.company)

    @api.model_create_multi
    def create(self,vals_list):
        for vals in vals_list:
            vals['company_id']=self.env.company.id
            vals['result']=False
        return super().create(vals_list)

    def write(self,vals):
        if 'company_id' in vals or 'result' in vals:
            raise AccessError(_('No puede alterar la empresa ni los resultados de la revision.'))
        return super().write(vals)


    def action_review(self):
        self.ensure_one()
        self.check_access('write')
        data=self.env['hr.employee.markings']._observations(self.date_init,self.date_end)
        result='\n'.join(
            f"{r['date']} | {r['employee']} | {r['first'] or '-'} | {r['last'] or '-'} | {r['distinct']} | {'Revisar' if r['review'] else 'Registrado'}"
            for r in data) or _('Sin registros en este intervalo.')
        super(WizarCamaronCuatrero,self).write({'result':result})
        return {'name':'Revision de marcaciones','type':'ir.actions.act_window','res_model':self._name,'res_id':self.id,'view_mode':'form','target':'new'}

    @api.model
    def filter_camaron_cuatrero(self, vals):
        raise UserError(_('Use la revision nativa de registros. No se infieren tardanzas ni horas extra.'))
