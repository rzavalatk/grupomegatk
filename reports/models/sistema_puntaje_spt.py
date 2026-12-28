from odoo import models, fields, api, Command, _
from odoo.exceptions import AccessError, ValidationError
from collections import defaultdict
from datetime import datetime

import logging
import base64
import io
from odoo.tools.misc import xlsxwriter

_logger = logging.getLogger(__name__)

class SistemaPuntajeSoporte(models.Model):
    _name = 'sistema.puntaje.soporte'
    _description = 'Sistema de puntaje para comisiones de soporte tecnico'

    def _compute_name(self):
        for record in self:
            record.name = 'Puntaje del ' + str(record.fecha_inicio) + ' al ' + str(record.fecha_final) + ' de ' + str(record.company_id.name)  

    name = fields.Char("Nombre", compute='_compute_name')
    company_id = fields.Many2one(
        "res.company", "Compañia", default=lambda self: self.env.company.id, required=True, readonly=True)
    users_ids = fields.Many2many("res.users", "puntaje_id", string="Usuarios")
    fecha_inicio = fields.Date('Fecha inicial')
    fecha_final = fields.Date('Fecha final')
    
    state = fields.Selection([
        ("borrador", "Borrador"),
        ("hecho", "Hecho"),
        ("cancelado", "Cancelado")
    ], string="Estado", default="borrador")
    
    tabla_puntaje = fields.One2many(
        'sistema.tabla.puntaje', 'sistema_puntaje', string="Tabla de puntos", readonly=True)
    
    tabla_detalle = fields.One2many(
        'sistema.detalles.puntaje', 'sistema_puntaje', string="Detalles", readonly=True)
    
    stage_id = fields.Many2one('crm.stage', string='Etapa cerrada de soporte')
    tickets_ids = fields.Many2many('crm.lead', 'reports_score_ticket_rel',
                                  'report_id', 'ticket_id', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('company_id',self.env.company.id) != self.env.company.id:
                raise AccessError(_('El reporte debe pertenecer a la empresa actual.'))
            if vals.get('state','borrador') != 'borrador':
                raise ValidationError(_('Genere el reporte como borrador.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'company_id' in vals and any(r.company_id.id != vals['company_id'] for r in self):
            raise AccessError(_('No se puede reasignar la empresa del reporte.'))
        if vals.get('state') == 'hecho' or any(r.state == 'hecho' for r in self):
            raise ValidationError(_('El reporte confirmado no debe modificarse directamente.'))
        return super().write(vals)

    def unlink(self):
        if any(r.state == 'hecho' for r in self):
            raise ValidationError(_('No se elimina un reporte confirmado.'))
        return super().unlink()

    def _score_rows(self):
        self.ensure_one()
        if self.company_id != self.env.company:
            raise AccessError(_('Seleccione la empresa del reporte.'))
        if not self.users_ids or not self.stage_id or not self.fecha_inicio or not self.fecha_final or self.fecha_inicio > self.fecha_final:
            raise ValidationError(_('Seleccione técnicos, etapa de cierre e intervalo válido.'))
        if any(self.company_id not in u.company_ids for u in self.users_ids):
            raise AccessError(_('Los técnicos deben pertenecer a la empresa.'))
        tickets = self.env['crm.lead'].search([
            ('company_id','=',self.company_id.id), ('date_deadline','>=',self.fecha_inicio),
            ('date_deadline','<=',self.fecha_final), ('puntuado','=',False),
            ('user_id','in',self.users_ids.ids), ('stage_id','=',self.stage_id.id),
            ('marca_spt','!=',False), ('servicio_spt','!=',False)], order='id')
        rows, totals = [], defaultdict(lambda: [0.0,0.0,0.0])
        slots = {'taller':0,'visita':1,'llamada':2}
        values = ('puntaje_taller','puntaje_visita','puntaje_llamada')
        names = ('taller_id','visita_id','llamada_id')
        for user in self.users_ids:
            totals[user.id]
        for ticket in tickets:
            techs = [ticket.user_id] + [u for u in (ticket.tecnico_asistente_1,
                ticket.tecnico_asistente_2,ticket.tecnico_asistente_3) if u]
            if len(set(u.id for u in techs)) != len(techs) or any(self.company_id not in u.company_ids for u in techs):
                raise ValidationError(_('Revise los técnicos duplicados o de otra empresa en el ticket.'))
            if ticket.tipo_servicio not in slots or ticket.servicio_spt.marca_id != ticket.marca_spt:
                raise ValidationError(_('Revise la marca y el tipo de servicio del ticket.'))
            weights = {1:(1,), 2:(0.5,0.5), 3:(0.4,0.3,0.3), 4:(0.25,0.25,0.25,0.25)}[len(techs)]
            idx = slots[ticket.tipo_servicio]
            points = ticket.servicio_spt[values[idx]]
            for pos,(tech,weight) in enumerate(zip(techs,weights)):
                entry = [0.0,0.0,0.0]
                entry[idx] = points * weight
                totals[tech.id][idx] += entry[idx]
                rows.append(dict(zip(names,entry),tecnico_id=tech.id,
                    rol='Tecnico' if pos == 0 else 'Asistente', marcas_id=ticket.marca_spt.name,
                    servicio_id=ticket.servicio_spt.name,ticket_id=ticket.id))
        summary = [dict(zip(names,v),tecnico_id=uid,total=sum(v)) for uid,v in sorted(totals.items())]
        return tickets,rows,summary

    def generate_report(self):
        self.ensure_one()
        self.check_access('write')
        if self.state != 'borrador':
            raise ValidationError(_('Solo se puede calcular un borrador.'))
        tickets, rows, summary = self._score_rows()
        self.write({'tickets_ids':[Command.set(tickets.ids)],
                    'tabla_detalle':[Command.clear()]+[Command.create(v) for v in rows],
                    'tabla_puntaje':[Command.clear()]+[Command.create(v) for v in summary]})
        return True

    def action_confirm(self):
        self.ensure_one()
        self.check_access('write')
        if self.state != 'borrador' or not self.tickets_ids:
            raise ValidationError(_('Genere un reporte con tickets antes de confirmar.'))
        self.tickets_ids.check_access('write')
        # Serialize overlapping score confirmations in the database. The
        # source set is revalidated after the lock, without sudo.
        self.env.cr.execute('SELECT id FROM crm_lead WHERE id IN %s ORDER BY id FOR UPDATE',
                            (tuple(self.tickets_ids.ids),))
        self.tickets_ids.invalidate_recordset(['puntuado'])
        tickets, rows, summary = self._score_rows()
        if set(tickets.ids) != set(self.tickets_ids.ids):
            raise ValidationError(_('Los tickets cambiaron. Genere y revise el reporte nuevamente.'))
        def key(v):
            return (v['ticket_id'],v['tecnico_id'],v['rol'],v['marcas_id'],v['servicio_id'],
                    v['taller_id'],v['visita_id'],v['llamada_id'])
        old = [(d.ticket_id.id,d.tecnico_id.id,d.rol,d.marcas_id,d.servicio_id,
                d.taller_id,d.visita_id,d.llamada_id) for d in self.tabla_detalle]
        if sorted(old) != sorted(key(v) for v in rows):
            raise ValidationError(_('El detalle cambió. Genere y revise el reporte nuevamente.'))
        tickets.check_access('write')
        tickets.write({'puntuado': True})
        self.write({'tabla_puntaje':[Command.clear()]+[Command.create(v) for v in summary]})
        super(SistemaPuntajeSoporte, self).write({'state':'hecho'})
        return True

    def exportar_excel(self):
        self.ensure_one()
        self.check_access('read')
        if not self.env.su and not self.env.user.has_group('base.group_allow_export'):
            raise AccessError(_('No tiene permiso para exportar.'))
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})

        # Crear hojas de Excel
        worksheet_puntaje = workbook.add_worksheet('Tabla de puntajes')
        worksheet_detalles = workbook.add_worksheet(f'Tabla de detallado de tickets')

        # Definir formatos
        header_format = workbook.add_format({'bold': True, 'align': 'center'})
        
        # Función para escribir encabezados y datos en una hoja y ajustar el tamaño de las columnas
        def escribir_hoja(worksheet, encabezados, datos, col_widths):
            # Ajustar el tamaño de las columnas
            for col, width in enumerate(col_widths):
                worksheet.set_column(col, col, width)
            
            # Escribir los encabezados
            for col, encabezado in enumerate(encabezados):
                worksheet.write(0, col, encabezado, header_format)
            
            # Escribir los datos
            row = 1
            for record in datos:
                for col, value in enumerate(record):
                    worksheet.write(row, col, value)
                row += 1

        # Encabezados y anchos de columnas
        encabezados_lines_puntaje = ['Tecnico','Puntos taller', 'Puntos visita', 'Puntos llamada', 'Total puntos']
        col_widths_lines_puntaje = [45, 20, 20, 20, 20]  # Ajusta estos valores según sea necesario
        
        encabezados_reports_detalles = ['Tecnico', 'Rol', 'Marca', 'Servicio', 'Puntos taller', 'Puntos visita', 'Puntos llamada']
        col_widths_reports_detalles = [45, 25, 35, 35, 25, 25, 25]  # Ajusta estos valores según sea necesario
        
        # Preparar los datos
        datos_lines_from_puntaje = [
            (
                record.tecnico_id.name,
                record.taller_id,
                record.visita_id,
                record.llamada_id,
                record.total,
            )
            for record in self.tabla_puntaje
        ]
        
        datos_lines_to_detalles = [
            (
                record.tecnico_id.name,
                record.rol,
                record.marcas_id,
                record.servicio_id,
                record.taller_id,
                record.visita_id,
                record.llamada_id,
                
            )
            for record in self.tabla_detalle
        ]
        
        # Escribir datos en las hojas correspondientes y ajustar el tamaño de las columnas
        escribir_hoja(worksheet_puntaje, encabezados_lines_puntaje, datos_lines_from_puntaje, col_widths_lines_puntaje)
        escribir_hoja(worksheet_detalles, encabezados_reports_detalles, datos_lines_to_detalles, col_widths_reports_detalles)
        
        workbook.close()
        output.seek(0)

        # Crear el adjunto
        attachment = self.env['ir.attachment'].create({
            'name': f'reporte_puntaje_spt_{self.fecha_inicio}_{self.fecha_final}.xlsx',
            'type': 'binary',
            'datas': base64.b64encode(output.getvalue()),
            'res_model': self._name, 'res_id': self.id, 'public': False,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        })

        # Devolver la acción para descargar el archivo
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
    
class TablaPuntaje(models.Model):
    _name = "sistema.tabla.puntaje"
    _description = "Tabla de puntaje del sistema para puntuar comisiones a soporte"

    sistema_puntaje = fields.Many2one(
        'sistema.puntaje.soporte', string="Tabla de puntos", ondelete='cascade')

    tecnico_id = fields.Many2one('res.users', string='Tecnico')
    marcas_id = fields.Char('Marca mas puntuada')
    servicio_id = fields.Char('Servicio mas puntuado')
    taller_id = fields.Float('Puntos taller')
    visita_id = fields.Float('Puntos visita')
    llamada_id = fields.Float('Puntos llamada')
    total = fields.Float('Total')

    @api.model_create_multi
    def create(self, vals_list):
        parents = self.env['sistema.puntaje.soporte'].browse(
            [v['sistema_puntaje'] for v in vals_list if v.get('sistema_puntaje')])
        if any(p.state == 'hecho' for p in parents):
            raise ValidationError(_('El reporte confirmado no debe modificarse.'))
        return super().create(vals_list)

    def write(self, vals):
        parents = self.sistema_puntaje
        if vals.get('sistema_puntaje'):
            parents |= self.env['sistema.puntaje.soporte'].browse(vals['sistema_puntaje'])
        if any(p.state == 'hecho' for p in parents):
            raise ValidationError(_('El reporte confirmado no debe modificarse.'))
        return super().write(vals)

    def unlink(self):
        if any(p.state == 'hecho' for p in self.sistema_puntaje):
            raise ValidationError(_('El reporte confirmado no debe modificarse.'))
        return super().unlink()

    @api.constrains('sistema_puntaje','tecnico_id')
    def _check_scope(self):
        for line in self:
            if not line.sistema_puntaje or line.sistema_puntaje.company_id != self.env.company or self.env.company not in line.tecnico_id.company_ids:
                raise AccessError(_('El técnico debe pertenecer a la empresa del reporte.'))


class PuntajeDetalles(models.Model):
    _name = "sistema.detalles.puntaje"
    _description = "Resumen detallado de los tickets puntuados"

    sistema_puntaje = fields.Many2one(
        'sistema.puntaje.soporte', string="Detalles", ondelete='cascade')

    tecnico_id = fields.Many2one('res.users', string='Tecnico')
    rol = fields.Char('Rol')
    ticket_id = fields.Many2one('crm.lead', string='Ticket')
    marcas_id = fields.Char('Marca ')
    servicio_id = fields.Char('Servicio')
    taller_id = fields.Float('Puntos taller')
    visita_id = fields.Float('Puntos visita')
    llamada_id = fields.Float('Puntos llamada')

    @api.model_create_multi
    def create(self, vals_list):
        parents = self.env['sistema.puntaje.soporte'].browse(
            [v['sistema_puntaje'] for v in vals_list if v.get('sistema_puntaje')])
        if any(p.state == 'hecho' for p in parents):
            raise ValidationError(_('El reporte confirmado no debe modificarse.'))
        return super().create(vals_list)

    def write(self, vals):
        parents = self.sistema_puntaje
        if vals.get('sistema_puntaje'):
            parents |= self.env['sistema.puntaje.soporte'].browse(vals['sistema_puntaje'])
        if any(p.state == 'hecho' for p in parents):
            raise ValidationError(_('El reporte confirmado no debe modificarse.'))
        return super().write(vals)

    def unlink(self):
        if any(p.state == 'hecho' for p in self.sistema_puntaje):
            raise ValidationError(_('El reporte confirmado no debe modificarse.'))
        return super().unlink()

    @api.constrains('sistema_puntaje','tecnico_id','ticket_id')
    def _check_scope(self):
        for line in self:
            if not line.sistema_puntaje or line.sistema_puntaje.company_id != self.env.company or self.env.company not in line.tecnico_id.company_ids or line.ticket_id.company_id != self.env.company:
                raise AccessError(_('El ticket y técnico deben pertenecer a la empresa del reporte.'))
