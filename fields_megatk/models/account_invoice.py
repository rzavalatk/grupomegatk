# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.addons.account.models.account_move import BYPASS_LOCK_CHECK
from collections import defaultdict
import logging
import math
import time

_logger = logging.getLogger(__name__)


#Campo de comisión pagada en las facturas
class Account_Move(models.Model):
    _inherit = "account.move"

    @api.model
    def _move_requires_sales_team(self, move_type):
        return move_type in ('out_invoice', 'out_refund', 'out_receipt')

    @api.model
    def _get_sales_team_for_company(self, company_id):
        team_domain = [('company_id', 'in', [company_id, False])]
        user_team = self.env['crm.team'].search(
            [('member_ids', '=', self.env.user.id)] + team_domain,
            limit=1,
        )
        if user_team:
            return user_team
        return self.env['crm.team'].search(team_domain, limit=1)

    def _is_scrap_generated_move(self):
        self.ensure_one()
        if 'stock_move_id' not in self._fields:
            return False
        stock_move = self.stock_move_id
        return bool(stock_move and 'scrap_id' in stock_move._fields and stock_move.scrap_id)

    def _allow_invoice_without_quote(self, company_id=None):
        can_by_group = self.env.user.has_group('fields_megatk.facturar_sin_cotizacion')
        company = self.env['res.company'].browse(company_id) if company_id else self.env.company
        is_lenka = ((company.name or '').strip().upper() == 'INVERSIONES LENKA')
        return can_by_group or is_lenka

    def _get_fallback_invoice_origin(self, partner_id, company_id):
        if not partner_id:
            return 'SIN COTIZACION'
        fallback_order = self.env['sale.order'].search([
            ('partner_id', '=', partner_id),
            ('company_id', '=', company_id),
        ], order='id desc', limit=1)
        return fallback_order.name if fallback_order else 'SIN COTIZACION'

    def _get_sale_order_from_origin(self, invoice_origin, company_id=None):
        """Return the quotation linked to an invoice without modifying the invoice."""
        if not invoice_origin:
            return self.env['sale.order']

        domain = [('name', '=', invoice_origin)]
        if company_id:
            domain.append(('company_id', '=', company_id))
        return self.env['sale.order'].search(domain, limit=1)

    @api.depends('invoice_origin', 'company_id')
    def _compute_contacto(self):
        for move in self:
            quotation = move._get_sale_order_from_origin(
                move.invoice_origin,
                move.company_id.id,
            )
            move.x_contacto = quotation.x_contacto if quotation else False
    
    # Override para quitar el requisito de team_id
    team_id = fields.Many2one(
        'crm.team',
        check_company=True,
        required=False,
    )
        
    x_comision = fields.Selection([('1','SI'),('2','NO')], string='Comisión Pagada', required=True, default='2')
    invoice_payment_term_id = fields.Many2one('account.payment.term', string='Payment Terms',
        check_company=True,
        readonly=False, required=False,)
    
    @api.constrains('team_id')
    def _check_team_id(self):
        """Override la constraint para permitir team_id vacío en asientos que no sean facturas de venta"""
        for record in self:
            # Solo valida si es factura de venta (out_invoice)
            if record.move_type == 'out_invoice' and not record.team_id:
                # Aquí podríamos lanzar error si queremos, pero lo dejamos pasar
                pass
    invoice_payment_term_id = fields.Many2one('account.payment.term', string='Payment Terms',
        check_company=True,
        readonly=False, required=False,)
    
    sorteo_id = fields.Many2one('sorteo.sorteo', string='Sorteo')
    x_student = fields.Boolean(string='Es Estudiante', default=False)
    x_contacto = fields.Char('Contacto de referencia', compute='_compute_contacto')
    n_tickets_acum = fields.Integer('Tickets')
    mostrar_direccion = fields.Boolean(string='¿Mostrar Dirección de contacto?', default=False)
    certificado_deposito = fields.Boolean(string='¿Certificado de Deposito?', default=False)
    x_zonac = fields.Char(
        related='partner_id.x_zonac',
        string='Zona Cliente',
        store=True,
    )

    digital_signature = fields.Binary(string="Signature")
    digital_signature_name = fields.Char(string="Signature Name")
    digital_signature_type = fields.Selection(
        selection=[
            ("pdf", "PDF"),
            ("png", "PNG"),
            ("jpg", "JPG"),
        ],
        string="Signature Type",
        default="pdf",
    )
    
    """departamentos = fields.Many2one('departamentos.departamentos', string='Departamentos')
    ciudad = fields.Many2one('departamentos.ciudad', string='Ciudad', domain="[('departamento.id', '=', departamentos.id)]")
    """
    @api.onchange('invoice_user_id')
    def _onchange_vendedor(self):
        if self.invoice_user_id.id == 59:
            self.team_id = self.env['crm.team'].search([('id', '=', 47)], limit=1)
        else:
            pass
        
    @api.model_create_multi
    def create(self, vals_list):
        """Asegurar team_id + Condicion que busca si la factura es al credito"""

        if isinstance(vals_list, dict):
            vals_list = [vals_list]

        can_invoice_without_quote = self.env.user.has_group('fields_megatk.facturar_sin_cotizacion')
        allow_lenka_company = (self.env.company.name or '').strip().upper() == 'INVERSIONES LENKA'
        
        # Primero: Asegurar team_id solo en documentos de venta
        for vals in vals_list:
            move_type = vals.get('move_type') or self.env.context.get('default_move_type') or 'entry'
            if self._move_requires_sales_team(move_type):
                if not vals.get('team_id'):
                    company_id = vals.get('company_id') or self.env.company.id
                    team = self._get_sales_team_for_company(company_id)
                    if team:
                        vals['team_id'] = team.id

                allow_without_quote = can_invoice_without_quote or allow_lenka_company
                if allow_without_quote and not vals.get('invoice_origin'):
                    invoice_partner_id = vals.get('partner_id')
                    invoice_company_id = vals.get('company_id') or self.env.company.id
                    vals['invoice_origin'] = self._get_fallback_invoice_origin(invoice_partner_id, invoice_company_id)

                invoice_company_id = vals.get('company_id') or self.env.company.id
                quotation = self._get_sale_order_from_origin(
                    vals.get('invoice_origin'),
                    invoice_company_id,
                )
                if quotation:
                    vals.setdefault('sorteo_id', quotation.sorteo_id.id)
                    vals.setdefault('x_student', quotation.x_student)
        
        # Segundo: Validar crédito
        company_id = self.env.user.company_id.id
        for vals in vals_list:
            term_id = vals.get('invoice_payment_term_id')
            if term_id:
                term = self.env['account.payment.term'].browse(term_id)
                if term.line_ids and any(line.nb_days > 0 for line in term.line_ids):
                    partner = self.env['res.partner'].browse(vals.get('partner_id'))
                    if partner:
                        if partner.phone:
                            if partner.street and partner.city:
                                pass  # Continuar
                            else:
                                raise UserError(_("ERROR: Contacto no tiene el campo calle o ciudad de la dirección, agregar antes de crear facturas al credito."))
                        else:
                            raise UserError(_("ERROR: Contacto no tiene número de teléfono o móvil, agregar alguno de los dos antes de crear facturas al credito."))

        try:
            return super().create(vals_list)
        except AttributeError as error:
            if (can_invoice_without_quote or allow_lenka_company) and "origin" in str(error):
                for vals in vals_list:
                    if vals.get('invoice_origin') == 'SIN COTIZACION':
                        vals.pop('invoice_origin', None)
                return super().create(vals_list)
            raise

    def write(self, vals):
        vals = dict(vals)
        if not vals.get('invoice_origin'):
            for move in self:
                if not self._move_requires_sales_team(move.move_type):
                    continue

                write_company_id = vals.get('company_id') or move.company_id.id
                if not self._allow_invoice_without_quote(write_company_id):
                    continue

                current_origin = vals.get('invoice_origin') or move.invoice_origin
                if current_origin:
                    continue

                write_partner_id = vals.get('partner_id') or move.partner_id.id
                vals['invoice_origin'] = self._get_fallback_invoice_origin(write_partner_id, write_company_id)
                break

        return super().write(vals)

    def web_read(self, specification):
        try:
            return super().web_read(specification)
        except AttributeError as error:
            if "origin" not in str(error):
                raise

            field_names = list(specification.keys()) if isinstance(specification, dict) else []
            if 'id' not in field_names:
                field_names.append('id')
            return self.read(field_names)

    def button_draft(self):
        user = self.env.user
        has_new_group = user.has_group('fields_megatk.group_reset_invoice_to_draft')
        has_admin_group = bool(self.env.ref('sign_orders.group_admins', raise_if_not_found=False)) and user.has_group('sign_orders.group_admins')
        has_legacy_group_name = any(g.name == 'Permiso mandar a borrador facturas' for g in user.group_ids)

        if not (has_new_group or has_admin_group or has_legacy_group_name):
            raise UserError(_('No tiene permisos para restablecer facturas a borrador.'))

        return super(Account_Move, self.with_context(bypass_lock_check=BYPASS_LOCK_CHECK)).button_draft()

    #mostrar boton personalizado en factura (llama al mismo button_draft)
    def go_draft(self):
        return self.button_draft()
    
    @api.onchange('date_due')
    def update_move_lines(self):
        for move in self:
            for line in move.line_ids:
                line.date_maturity = move.date_due
                

    def action_post(self):
        for move in self:
            if (move.move_type in ('out_invoice', 'in_invoice')
                    and move.invoice_payment_term_id.credit
                    and not self.env.user.has_group('fields_megatk.factura_credito_manager')):
                raise UserError("No tienes permisos para validar esta factura.")
        # Asegurar team_id solo para documentos de venta ANTES de publicar
        for move in self:
            if self._move_requires_sales_team(move.move_type):
                if not move.team_id:
                    team = self._get_sales_team_for_company(move.company_id.id)
                    if team:
                        move.team_id = team.id

                quotation = move._get_sale_order_from_origin(
                    move.invoice_origin,
                    move.company_id.id,
                )
                if quotation:
                    if not move.sorteo_id:
                        move.sorteo_id = quotation.sorteo_id
                    move.x_student = quotation.x_student
            elif move.team_id and move._is_scrap_generated_move():
                move.team_id = False
        
        res = super(Account_Move, self).action_post()
        for move in self:
            move.generate_tickets()
        return res
    
    def enviar_email_qr(self):
        mail_template = self.env.ref('fields_megatk.mail_template_invoice_post')
        
        
        
        for invoice in self:
            if invoice.partner_id.email:
                qr_img_base64 = invoice.qr_image.decode('utf-8') if invoice.qr_image else ""
                email_values = {}

                if invoice.company_id.id == 8:
                    email_values = {
                        'email_from': 'megatk.no_reply@megatk.com',
                        #'email_to': 'dzuniga@megatk.com',
                        'email_to': invoice.partner_id.email,
                        #'email_cc': invoice.invoice_user_id.login
                    }
                elif invoice.company_id.id == 9:
                    email_values = {
                        'email_from': 'meditek.no_reply@megatk.com',
                        #'email_to': 'dzuniga@megatk.com',
                        'email_to': invoice.partner_id.email,
                        #'email_cc': invoice.invoice_user_id.login
                    }
                    
                email_context = {
                    'qr_image_base64': qr_img_base64
                }

                mail_template.sudo().with_context(email_context).send_mail(invoice.id, email_values=email_values, force_send=True)

    def generate_tickets(self):
        self.ensure_one()
        # Ordinary accounting must not require unrelated promotion access.
        # Preserve the historical accumulation for authorized readers and
        # the existing access checks when a raffle is actually selected.
        Ticket = self.env['sorteo.ticket']
        if not self.sorteo_id and not Ticket.has_access('read'):
            return
        tickets = 0
        flag = False
        dia_festivo = False
        
        #if self.sorteo_id and self.sorteo_id.compañia.id == self.company_id.id:
        if self.sorteo_id:
            
            if self.sorteo_id.fecha_inicio <= self.invoice_date <= self.sorteo_id.fecha_final:
                
                if self.amount_total >= 1000:
                    #({'ticket': "ticket x1"})
                    
                    tickets = math.floor(self.amount_total / 1000)

                    
                    for fechas in self.sorteo_id.fechas_festivas:
                        if self.invoice_date == fechas.fecha:
                            #({'ticket': "ticket x2"})
                            tickets = tickets * 2
                            flag = True
                            dia_festivo = True
                            break
                    
                    #_logger.warning("Generando ticket 1")

                    for move_line in self.line_ids:
                        if not flag:
                            for marca in self.sorteo_id.marcas:
                                if not flag:
                                    if move_line.product_id.marca_id.name:
                                        if marca.marcas.name:
                                            if move_line.product_id.marca_id.name == marca.marcas.name:
                                                
                                                if marca.fecha_inicial <= self.invoice_date <= marca.fecha_final:
                                                    #({'ticket': "ticket x2"})
                                                    tickets = tickets* 2
                                                    flag = True
                                                    break
                                
                            for producto in self.sorteo_id.productos:
                                if not flag:
                                    if move_line.product_id.name == producto.product.name:
                                        if producto.fecha_inicial <= self.invoice_date <= producto.fecha_final:
                                            tickets = tickets* 2
                                            flag = True
                                            break
                                    
                    if self.x_student:
                        #({'ticket': "ticket 3"})
                        tickets = tickets * 3

                # Crear los registros de tickets
                for ticket_data in range(tickets):
                    # Cambiar 'move_line_id' por 'name' o algún otro campo significativo
                    self.env['sorteo.ticket'].create({
                        'move_id': self.id,
                        'name': self.sorteo_id.sequence_id.prefix + '%%0%sd' % self.sorteo_id.sequence_id.padding % self.sorteo_id.sequence_id.number_next_actual,
                        'sorteo': self.sorteo_id.id,
                        'customer_id': self.partner_id.id,
                        'fecha': self.invoice_date,
                    })
                    
                    # Incrementa el número de la secuencia para el próximo ticket
                    self.sorteo_id.sequence_id.sudo().write({'number_next_actual': self.sorteo_id.sequence_id.number_next_actual + 1})
        
        tickets = self.env['sorteo.ticket'].search([('customer_id', '=', self.partner_id.id)],)
        self.n_tickets_acum = len(tickets)
        _logger.warning(tickets)   
        
    """def copy(self, default=None):
        self.ensure_one()
        allowed_company_name = "INVERSIONES LENKA"  # Cambia esto por el nombre de tu compañía
        if self.move_type != 'in_invoice':
            if self.company_id.name != allowed_company_name:
                raise UserError(_("No se permite duplicar facturas para esta compañía."))

        return super(Account_Move, self).copy(default)"""
        
    
class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    x_user_id = fields.Many2one('res.users',  string='Responsable')
    x_zonac = fields.Char(
        related='move_id.partner_id.x_zonac',
        string='Zona Cliente',
        store=True,
        readonly=True,
    )
    obj_padre = fields.Many2one('res.users', related="move_id.invoice_user_id", string="ResponsableTem", readonly=True)
    x_series = fields.Text("Series")
    tax_editable = fields.Boolean('tax e.')
    
    fecha_vencimiento_report = fields.Char(string='referencia de factura/Fecha de vencimiento (Reporte)', compute='_compute_fecha_vencimiento', )
    terminos_pago_report = fields.Char(string='referencia de factura/Terminos pago (Reporte)', compute='_compute_terminos_pago', )
    referencia_pago_report = fields.Char(string='referencia de factura/pago (Reporte)', compute='_compute_ref_pago', )
    fecha_pago_report = fields.Char(string='referencia de factura/fecha de pago (Reporte)', compute='_compute_ref_pago', )
    nombre_empresa_report = fields.Char(string='referencia de factura/Empresa (Reporte)', compute='_compute_ref_empresa', )
    numero_interno_report = fields.Char(string='referencia de factura/Numero Interno (Reporte)', compute='_compute_ref_empresa', )
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # ✅ Ignorar cuentas que no sean 8672 o 8670
            if vals.get('account_id') not in [8672, 8670]:
                _logger.warning(f"Ignorado account_id: {vals.get('account_id')}")
                continue
            move = self.env['account.move'].browse(vals['move_id'])
            if move.move_type == 'entry':
                if move.journal_id.id == 1088:  # Caso de Meditek
                    if vals.get('account_id') == 8672:
                        vals['account_id'] = 2680
                elif move.journal_id.id == 1087:
                    if vals.get('account_id') == 8670:
                        vals['account_id'] = 2676
        return super(AccountMoveLine, self).create(vals_list)
    
    @api.depends('move_id.invoice_origin')
    def _compute_responsable_cotizacion(self):
        for line in self:
            if line.move_id.invoice_origin and line.move_id.move_type == "out_invoice":
                cotizacion = self.env['sale.order'].search([('name', '=', line.move_id.invoice_origin)], limit=1)
                line.x_user_id = cotizacion.user_id if cotizacion.user_id else False
                """for lines in cotizacion.order_line:
                    line.x_user_id = lines.x_user_id if line.product_id.id == cotizacion.order_line.product_id.id else False"""
            else:
                line.x_user_id = self.env.user
                
    @api.depends('move_id.invoice_date_due')
    def _compute_fecha_vencimiento(self):
        for line in self:
            line.fecha_vencimiento_report = line.move_id.invoice_date_due
    
    @api.depends('move_id.invoice_payment_term_id')
    def _compute_terminos_pago(self):
        for line in self:
            line.terminos_pago_report = line.move_id.invoice_payment_term_id.display_name
    
    """@api.depends('move_id.invoice_payments_widget')
    def _compute_ref_pago(self):
        
        for line in self:
            payments_ref = self.env['account.payment'].search([('ref', '=', line.move_id.name)], limit=1)
            line.referencia_pago_report = payments_ref.name
            line.fecha_pago_report = payments_ref.date"""
            
    @api.depends('move_id.invoice_payments_widget')
    def _compute_ref_pago(self):
        # Obtener todas las referencias y fechas de pago únicas en una sola búsqueda
        payments_refs = self.env['account.payment'].search([
            ('memo', 'in', self.mapped('move_id.name'))
        ])

        # Crear un diccionario de referencias de pago y fechas de pago para facilitar el acceso
        payments_data = {payment.memo: (payment.name, payment.date) for payment in payments_refs}

        for line in self:
            # Obtener la referencia de pago y la fecha de pago desde el diccionario
            payment_info = payments_data.get(line.move_id.name)
            
            # Asignar valores a los campos calculados
            line.referencia_pago_report = payment_info[0] if payment_info else False
            line.fecha_pago_report = payment_info[1] if payment_info else False

            
    @api.depends('move_id.partner_id')
    def _compute_ref_empresa(self):
        for line in self:
            line.nombre_empresa_report = line.move_id.partner_id.name
            line.numero_interno_report = line.move_id.internal_number
                
    '''@api.depends('move_id.invoice_origin')
    def _compute_serie(self):
        for line in self:
            if line.move_id.invoice_origin:
                cotizacion = self.env['sale.order'].search([('name', '=', line.move_id.invoice_origin)], limit=1)
                line.x_series = cotizacion.order_line.x_series if cotizacion.order_line.x_series else False
                """for lines in cotizacion.order_line:
                    line.x_series = lines.x_series if line.product_id.id == cotizacion.order_line.product_id.id else False"""
            else:
                line.x_series = "d"'''
    
    #date_maturity = fields.Date(string='Due Date', index=True, tracking=True, related='move_id.date_due',
    #    help="This field is used for payable and receivable journal entries. You can put the limit date for the payment of this line.")

    @api.onchange('product_id')
    def product_id_change1(self):
        self.x_user_id = self.obj_padre.id
        self.x_series = self.product_id.name

   
