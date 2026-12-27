# -*- coding: utf-8 -*-
from datetime import date
from io import BytesIO
from math import isfinite
from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
import xlsxwriter


class Usuarios(models.Model):
    _inherit = 'res.users'
    comision_id = fields.Many2one('account.comisiones')


class Facturas(models.Model):
    _inherit = 'account.move'
    comision_id = fields.Many2one('account.comisiones')


class ComisionesLine(models.Model):
    _name = 'account.comisiones.line'
    _order = 'user_id asc'
    _description = 'Detalle de comisión'

    vencimiento = [{'from':0,'to':14,'pay':100},{'from':15,'to':44,'pay':50},
                   {'from':45,'to':74,'pay':10},{'from':75,'to':100,'pay':0}]

    @api.depends('antiguedad_pago')
    def _pocentaje_pago(self):
        for line in self:
            # Compute always assigns a value. Processing rejects ages outside
            # the established legacy ranges, rather than inventing a payout.
            line.pocentaje_pago = next((b['pay'] for b in line.vencimiento
                if b['from'] <= line.antiguedad_pago <= b['to']), 0)

    @api.depends('forma_comision','pocentaje_pago')
    def _comision_pagar(self):
        for line in self:
            line.comision_pagar = line.forma_comision * line.pocentaje_pago / 100

    comision_id = fields.Many2one("account.comisiones")
    user_id = fields.Many2one("res.users", "Comercial")
    invoice_line_id = fields.Many2one(
        "account.move.line", string="Linea de Factura")
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.user.company_id.currency_id.id)
    posible_comision = fields.Monetary("Comision Posible")
    forma_comision = fields.Monetary("Com Forma Pago")
    comision_pagar = fields.Monetary("Comision a Pagar",compute=_comision_pagar)
    antiguedad_pago = fields.Integer("Antigüedad del pago")
    pocentaje_pago = fields.Float("Pago %",compute=_pocentaje_pago)
    pocentaje_comision = fields.Float("%")


    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            batch=self.env['account.comisiones'].browse(vals.get('comision_id')).exists()
            aml=self.env['account.move.line'].browse(vals.get('invoice_line_id')).exists()
            if not batch or not aml:
                raise ValidationError(_('El detalle requiere una factura y una comisión.'))
            batch._check_operator()
            batch._require_state('draft')
            aml.check_access('read')
            if (aml.company_id != batch.company_id or aml.move_id.invoice_user_id not in batch.users_ids
                    or aml.move_id.comision_id != batch or aml.move_id.move_type != 'out_invoice'):
                raise ValidationError(_('La factura no pertenece a los vendedores y empresa seleccionados.'))
        return super().create(vals_list)

    def write(self, vals):
        raise UserError(_('Los detalles de comisión se calculan desde las facturas.'))

    def _set_calculated(self, vals):
        return super(ComisionesLine,self).write(vals)

    def unlink(self):
        for batch in self.comision_id:
            batch._check_operator()
            batch._require_state('draft','init','proccess')
        return super().unlink()


class Comisiones(models.Model):
    _name = 'account.comisiones'
    _order = 'create_date desc'
    _description = 'Comisiones de vendedores'

    @api.depends('users_ids','company_id','type','date')
    def _name_(self):
        for rec in self:
            if len(rec.users_ids) == 1:
                rec.name = '%s // %s' % (rec.users_ids.name, rec.date)
            else:
                rec.name = '%s - %s // %s' % (rec.company_id.name or '', rec.type or '',rec.date or '')

    name = fields.Char("Comisión", compute=_name_)
    company_id = fields.Many2one(
        "res.company", "Compañia", default=lambda self: self.env.company.id)
    users_ids = fields.Many2many("res.users", "comision_id", string="Usuarios")
    comision_line = fields.One2many(
        "account.comisiones.line", "comision_id", string="Lineas de comision")
    facturas_ids = fields.One2many(
        "account.move", "comision_id", string="Facturas")
    date = fields.Date("Hasta la Fecha", default=fields.Date.context_today)
    type = fields.Selection([
        ("Soporte", "Soporte"),
        ("Vantas", "Ventas"),
    ], string="Tipo de comisiones",required=True)
    state = fields.Selection([
        ("draft", "Borrador"),
        ("init", "Iniciado"),
        ("proccess", "Proceso"),
        ("done", "Hecho"),
        ("cancel", "Cancelado")
    ], string="Estado", default="draft")

    def _check_operator(self):
        if not self.env.user.has_group('hr.group_hr_user'):
            raise AccessError(_('No tiene permiso para gestionar comisiones.'))
        self.check_access('write')
        if any(rec.company_id not in rec.env.companies for rec in self):
            raise AccessError(_('La comisión pertenece a otra empresa.'))

    def _require_state(self,*states):
        if any(rec.state not in states for rec in self):
            raise UserError(_('La comisión no está en el estado requerido.'))

    def _lock_batch(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM account_comisiones WHERE id=%s FOR UPDATE',[self.id])
        self.invalidate_recordset()
        self.comision_line.invalidate_recordset()

    def _transition(self, vals):
        return super(Comisiones,self).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group('hr.group_hr_user'):
            raise AccessError(_('No tiene permiso para preparar comisiones.'))
        for vals in vals_list:
            company=self.env['res.company'].browse(vals.get('company_id') or self.env.company.id)
            if company not in self.env.companies:
                raise AccessError(_('La comisión requiere una empresa autorizada.'))
            if vals.get('state','draft') != 'draft' or vals.get('facturas_ids') or vals.get('comision_line'):
                raise ValidationError(_('La comisión nueva debe estar en borrador sin facturas.'))
        return super().create(vals_list)

    def write(self, vals):
        self._check_operator()
        self._require_state('draft')
        if {'state','facturas_ids','comision_line'} & vals.keys():
            raise ValidationError(_('Use las acciones de cálculo para cambiar el estado y detalles.'))
        return super().write(vals)

    def unlink(self):
        self._check_operator()
        self._require_state('draft','cancel')
        return super().unlink()

    def volver_borrador(self):
        self._check_operator()
        self._lock_batch()
        self._require_state('cancel')
        return self._transition({'state':'draft'})

    def cancel(self):
        self._check_operator()
        self._lock_batch()
        self._require_state('init','proccess')
        self.facturas_ids.check_access('write')
        self.facturas_ids.filtered(lambda inv: inv.comision_id == self).write({'comision_id':False})
        self.comision_line.unlink()
        return self._transition({'state':'cancel'})

    def _invoice_domain(self):
        self.ensure_one()
        return [('company_id','=',self.company_id.id),('invoice_date','<=',self.date),
                ('invoice_user_id','in',self.users_ids.ids),('move_type','=','out_invoice'),
                ('state','=','posted'),('x_comision','=','2'),('payment_state','=','partial'),
                ('comision_id','=',False)]

    def init_comisiones(self):
        self._check_operator()
        self._lock_batch()
        self._require_state('draft')
        if not self.users_ids or not self.date:
            raise ValidationError(_('Seleccione vendedores y fecha de corte.'))
        invoices=self.env['account.move'].search(self._invoice_domain())
        if not invoices:
            raise UserError(_('No hay facturas parciales pendientes de comisión en esta empresa.'))
        invoices.check_access('write')
        invoices.flush_recordset()
        self.env.cr.execute('SELECT id FROM account_move WHERE id IN %s ORDER BY id FOR UPDATE',[tuple(invoices.ids)])
        invoices.invalidate_recordset()
        invoices=invoices.filtered_domain(self._invoice_domain())
        if not invoices:
            raise UserError(_('Las facturas ya fueron asignadas a otra comisión.'))
        if self.comision_line or self.facturas_ids:
            raise ValidationError(_('Revise los detalles existentes antes de iniciar.'))
        values=[]
        for invoice in invoices:
            for line in invoice.invoice_line_ids.filtered(lambda l:l.display_type=='product'):
                values.append(Command.create({'user_id':invoice.invoice_user_id.id,
                    'invoice_line_id':line.id,'currency_id':invoice.currency_id.id}))
        if not values:
            raise UserError(_('No hay líneas de producto para calcular.'))
        with self.env.cr.savepoint():
            self._transition({'facturas_ids':[Command.set(invoices.ids)]})
            self._transition({'comision_line':values})
            return self._transition({'state':'init'})

    @api.model
    def rangeDate(self,dateInit,dateEnd):
        # The original range() counted zero days for an early payment.
        return max(0,(dateEnd-dateInit).days)

    def _latest_payment(self,invoice):
        # Native Odoo-20 relation, not legacy account.invoice.payment_ids.
        payments=invoice.reconciled_payment_ids.filtered(lambda p:p.date and p.date<=self.date)
        if not payments:
            raise ValidationError(_('No hay un pago nativo verificable antes del corte para %s; revise la política de comisión.') % invoice.name)
        return payments.sorted(key=lambda p:(p.date,p.id))[-1]

    def _legacy_percentage(self,aml):
        kind=aml.precio_id.name.tipo_precio if aml.precio_id else False
        if not kind:
            return 0
        if kind not in ('a','m') or aml.x_user_id.tipo_vendedor not in ('1','2'):
            raise ValidationError(_('Revise el tipo de precio o vendedor antes de calcular.'))
        pct=aml.product_id.x_comisiones_a if kind=='a' else aml.product_id.x_comisiones_m
        if aml.x_user_id.tipo_vendedor=='2':
            pct/=2
        return 2 if pct==2.5 else pct

    def proccess_comisiones(self):
        self._check_operator()
        self._lock_batch()
        self._require_state('init')
        prepared=[]
        for detail in self.comision_line:
            aml=detail.invoice_line_id
            invoice=aml.move_id
            if (invoice.comision_id != self or invoice.company_id != self.company_id
                    or invoice.state!='posted' or invoice.x_comision!='2'):
                raise ValidationError(_('La factura ya no corresponde a esta comisión.'))
            if not invoice.invoice_date_due:
                raise ValidationError(_('La factura no tiene fecha de vencimiento.'))
            payment=self._latest_payment(invoice)
            age=self.rangeDate(invoice.invoice_date_due,payment.date)
            if age>100:
                raise ValidationError(_('La antigüedad supera los rangos de la política anterior; requiere revisión.'))
            pct=self._legacy_percentage(aml)
            amount=invoice.currency_id.round(aml.quantity*aml.price_unit*pct/100)
            if not isfinite(amount) or amount<0:
                raise ValidationError(_('El importe de comisión requiere revisión.'))
            # Preserve the existing formula: full possible amount times age band.
            # Do not presume a new prorating policy for partial payments.
            prepared.append((detail,{'pocentaje_comision':pct,'posible_comision':amount,
                'forma_comision':amount,'antiguedad_pago':age,'currency_id':invoice.currency_id.id}))
        for detail,vals in prepared:
            detail._set_calculated(vals)
        return self._transition({'state':'proccess'})

    def depurar_facturas(self):
        self._check_operator()
        self._lock_batch()
        self._require_state('proccess')
        invoices=self.facturas_ids
        if not invoices or any(inv.comision_id != self or inv.x_comision!='2' or inv.company_id!=self.company_id for inv in invoices):
            raise ValidationError(_('Revise las facturas asignadas antes de marcar la comisión.'))
        invoices.check_access('write')
        invoices.write({'x_comision':'1'})
        return self._transition({'state':'done'})

    def quit_depurar_facturas(self):
        self._check_operator()
        self._lock_batch()
        self._require_state('done')
        invoices=self.facturas_ids
        if any(inv.comision_id != self or inv.company_id!=self.company_id for inv in invoices):
            raise ValidationError(_('Las facturas requieren revisión.'))
        invoices.check_access('write')
        invoices.write({'x_comision':'2'})
        return self._transition({'state':'proccess'})

    def generate_excel(self):
        self.ensure_one()
        self.check_access('read')
        self._require_state('proccess','done')
        vals=[]
        for detail in self.comision_line:
            aml=detail.invoice_line_id
            inv=aml.move_id
            payments=inv.reconciled_payment_ids.filtered(lambda p:p.date and p.date<=self.date)
            payment=payments.sorted(key=lambda p:(p.date,p.id))[-1:] if payments else payments
            kind=aml.precio_id.name.tipo_precio if aml.precio_id else ''
            vals.append({'Fecha creada':inv.invoice_date,'Fecha vencimiento':inv.invoice_date_due,
                'Número':inv.name,'Cliente':inv.partner_id.name,'Item':aml.name,
                'Cantidad':aml.quantity,'Precio unitario':aml.price_unit,
                'Responsable':aml.x_user_id.name,'Numero de Pagos':payment.name or '',
                'Fecha el ultimo pago':payment.date or '', 'Tipo de pago':payment.journal_id.name or '',
                'Tipo de vendedor':'Tienda' if aml.x_user_id.tipo_vendedor=='2' else 'Calle',
                'Precio':kind.upper() if kind else '', '%':detail.pocentaje_comision,
                'Comision Posible':detail.posible_comision,'Com Forma Pago':detail.forma_comision,
                'Antigüedad del pago':detail.antiguedad_pago,'Pago %':detail.pocentaje_pago,
                'Comision a Pagar':detail.comision_pagar,'Moneda':detail.currency_id.name})
        return {'data':vals,'name':'Comisiones '+self.name}

    def gen_excel(self):
        result=self.generate_excel()
        rows=result['data']
        if not rows:
            raise UserError(_('No hay datos para exportar.'))
        output=BytesIO()
        workbook=xlsxwriter.Workbook(output,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False})
        sheet=workbook.add_worksheet('Comisiones')
        headers=list(rows[0])
        sheet.write_row(0,0,headers)
        for i,row in enumerate(rows,1):
            sheet.write_row(i,0,[str(row[h]) if isinstance(row[h],date) else ('' if row[h] is None or row[h] is False else row[h]) for h in headers])
        workbook.close()
        attachment=self.env['ir.attachment'].create({'name':'Comisiones.xlsx','raw':output.getvalue(),
            'mimetype':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'res_model':self._name,'res_id':self.id,'public':False})
        return {'type':'ir.actions.act_url','url':'/web/content/%s?download=true'%attachment.id,'target':'self'}
