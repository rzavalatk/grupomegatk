# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError, AccessError

class ImportacionProducto(models.Model):
	_name='import.product.mega'
	_order = "name desc"
	_description = "Modulo de ponderación de productos importados con gastos"

	#Campos
	name = fields.Char(string="Name")
	descripcion = fields.Char("Descripción")
	stock_pick_ids = fields.Many2many(comodel_name="stock.picking", relation="x_stockpicking_impor_product_mega",column1="stock_picking_id",column2="import_mega_id", string="Transferencias",required=False,)
	import_line_id = fields.One2many("import.product.mega.line.purchase", "import_product_id", "Detalle de transferencia")
	import_gsto_id = fields.One2many("import.product.mega.line.gasto", "import_product_id", "Detalle de transferencia")
	currency_id = fields.Many2one('res.currency', 'Moneda', default=lambda self: self.env.company.currency_id.id)
	company_id = fields.Many2one('res.company', string='Company', change_default=True, required=True, default=lambda self: self.env.company)
	amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True, compute='_amount_all')
	amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all')
	amount_total = fields.Monetary(string='Total Facturación', store=True, readonly=True, compute='_amount_all')
	costo_id = fields.One2many("product.ponderacion", "ponderacion_id", "Ponderación por productos")

	amount_total_gasto = fields.Monetary(string='Total Gasto', store=True, readonly=True, compute='_amount_gasto')
	state = fields.Selection( [('draft', 'Borrador'), ('validado', 'Validado'), ('cancelado', 'Cancelado')], string="Estado", default='draft')
	sequence_id = fields.Many2one('ir.sequence', "Fiscal Number")

	total = fields.Float(string='Total', store=True, readonly=True,)
	porcentaje = fields.Float(string='Ponderación %', store=True, readonly=True,)

	res_parner_id = fields.Many2one('res.partner', string='Agente aduanero',domain=[('x_supplier','=',True), ])
	res_country = fields.Many2one('res.country', string='Pais',)
	res_country_state = fields.Many2one('res.country.state', string='Estado',)

	transpor_medio = fields.Selection( [('aereo', 'Aéreo'), ('courier', 'Courier Express'), ('maritimo', 'Marítimo')], string="Transporte",)
	puerto = fields.Selection( [('hodumares', 'Hondumares'),('puertocortes','Puerto Cortés'), ('swissport', 'Swissport'), ('san_lorenzo', 'San Lorenzo')], string="Puerto",)
	incoterms = fields.Selection( [('exw','EXW'),('fca','FCA'),('fas','FAS'),('fob','FOB'),('cfr','CFR'),('cif','CIF'),('cpt','CPT'),('cip','CIP'),('dat','DAT'),('dap','DAP'),('ddp','DDP')], string='Incoterms')

	date = fields.Date(string="Fecha", help="Fecha de ponderación", required=True,)

	#Borrar ponderación
	def unlink(self):
		if not self.state == 'draft':
			raise UserError(_('No se puede borrar las ponderaciones validadas'))
		res = super(ImportacionProducto, self).unlink()
		return res

	#Cancelar ponderación
	def cancelar_impor(self):
		if self.costo_id:
			for lis in self.costo_id:
				lis.unlink()
		self.write({'state': 'cancelado'})

	#Volver a borrador
	def back_draft(self):
		if self.costo_id:
			for lis in self.costo_id:
				lis.unlink()
		recepciones=self.stock_pick_ids
		for recepcion in recepciones:
			recepcion.write({
				'ponderacion':False,
				})
		self.write({'state': 'draft'})

	#Validar ponderación
	def validar(self):
		self.ensure_one()
		self.check_access('write')
		if not self.env.user.has_group('stock.group_stock_manager'):
			raise AccessError(_('Solo el responsable de inventario puede validar la ponderación.'))
		if self.state == 'validado':
			return
		if self.state != 'draft':
			raise UserError(_('Solo puede validar una ponderación en borrador.'))
		if self.company_id not in self.env.companies:
			raise AccessError(_('La ponderación pertenece a otra empresa.'))
		self.flush_recordset()
		self.env.cr.execute('SELECT id FROM import_product_mega WHERE id = %s FOR UPDATE', [self.id])
		self.invalidate_recordset()
		if self.state == 'validado':
			return
		if self.state != 'draft':
			raise UserError(_('Solo puede validar una ponderación en borrador.'))
		pickings = self.stock_pick_ids
		pickings.check_access('write')
		if not pickings or any(p.company_id != self.company_id or p.state != 'done' for p in pickings):
			raise ValidationError(_('Seleccione recepciones realizadas de la misma empresa.'))
		pickings.flush_recordset()
		self.env.cr.execute('SELECT id FROM stock_picking WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(pickings.ids)])
		pickings.invalidate_recordset()
		if any(p.ponderacion for p in pickings):
			raise ValidationError(_('Una recepción ya tiene ponderación calculada.'))
		# Recompute draft expense conversion from its original currency and date.
		# Historical validated values are not recomputed by migration.
		for expense in self.import_gsto_id:
			expense._onchange_amount()
		if self.currency_id.is_zero(self.amount_total) or self.amount_total <= 0 or self.amount_total_gasto < 0:
			raise ValidationError(_('La facturación debe ser positiva y los gastos no pueden ser negativos.'))
		products = self.import_line_id.product_id
		products.check_access('write')
		if any(p.company_id and p.company_id != self.company_id for p in products):
			raise ValidationError(_('Los productos deben pertenecer a la misma empresa o estar compartidos.'))
		received = pickings.move_ids.product_id.product_tmpl_id
		if products - received:
			raise ValidationError(_('Los productos deben corresponder a las recepciones seleccionadas.'))
		if any(l.quantity <= 0 or l.price_unit < 0 for l in self.import_line_id):
			raise ValidationError(_('La cantidad debe ser positiva y el precio no negativo.'))
		if not self.import_line_id:
			raise UserError(_('No existe detalle de facturación'))

		if not self.import_gsto_id:
			raise UserError(_('No existe detalle de gastos'))

		sequence_model = self.env["ir.sequence"].sudo()
		sequence_id = sequence_model.search([
			('company_id', '=', self.company_id.id),
			('name', '=', 'Ponderacion')
		], limit=1)

		if not sequence_id:
			values = {
				'name': 'Ponderacion',
				'prefix': 'POND. ',
				'company_id': self.company_id.id,
				'padding': 8,
			}
			sequence_id = sequence_model.create(values)

		self.write({'sequence_id': sequence_id.id})
		new_name = sequence_id.with_context(force_company=self.company_id.id).next_by_id()
		self.write({'name': new_name})
		
		self.total =  self.amount_total_gasto + self.amount_total
		self.porcentaje = 100 * (self.amount_total_gasto / self.amount_total)

		recepciones = self.stock_pick_ids
		for recepcion in recepciones:
			recepcion.write({
				'ponderacion':True,
				})

		line = self.import_line_id
		for product in line:
			producto = product.product_id
			document_cost = product.price_unit * (1 + self.amount_total_gasto / self.amount_total)
			costo_real = self.currency_id._convert(
				document_cost, self.company_id.currency_id, self.company_id,
				self.date or fields.Date.context_today(self), round=False)
			ponderacion_producto = self.porcentaje
			producto.write({
				'x_costo_real':costo_real,
				'x_ponderacion':ponderacion_producto,
				})
			obj_precio = self.env["product.ponderacion"]
			valores = {
				'product_id': producto.id,
				'ponderacion_id': self.id,
				'fecha_recepcion': product.fecha_done,
				'ponderacion': ponderacion_producto,
				'costo_real': costo_real,
			}
			id_precio = obj_precio.create(valores)
		# Preserve the recorded valuation date used for currency conversion.
		self.write({'state': 'validado'})

	@api.onchange('stock_pick_ids')
	def _onchange_stock_pick_ids(self):
		self.import_line_id = [(5, 0, 0)]  # Elimina todas las líneas existentes
		for recepcion in self.stock_pick_ids:
			for lineas in recepcion.move_ids:
				qty = lineas.quantity
				qty = lineas.uom_id._compute_quantity(qty, lineas.product_id.uom_id, round=False)
				valuation_day = fields.Date.to_date(recepcion.date_done or self.date or fields.Date.context_today(self))
				if lineas.purchase_line_id:
					purchase = lineas.purchase_line_id
					price = purchase.uom_id._compute_price(
						purchase.price_unit_discounted, lineas.product_id.uom_id)
					price_unit = purchase.currency_id._convert(
						price, self.currency_id, recepcion.company_id, valuation_day, round=False)
					taxes = purchase.tax_ids
				else:
					price_unit = recepcion.company_id.currency_id._convert(
						lineas.price_unit or 0.0, self.currency_id,
						recepcion.company_id, valuation_day, round=False)
					taxes = self.env['account.tax']

				if taxes:
					tax_data = taxes.compute_all(
						price_unit,
						currency=self.currency_id,
						quantity=qty,
						product=lineas.product_id,
						partner=False,
					)
					subtotal = tax_data.get('total_excluded', 0.0)
					total = tax_data.get('total_included', subtotal)
					tax = total - subtotal
				else:
					subtotal = qty * price_unit
					tax = 0.0
					total = subtotal
				vals = {
					'import_product_id': self.id,
					'product_id': lineas.product_id.product_tmpl_id.id,
					'name': lineas.description_picking or lineas.product_id.display_name,
					'price_total': total,
					'price_tax': tax,
					'taxes_id': [(6, 0, taxes.ids)],
					'price_unit': price_unit,
					'price_subtotal': subtotal,
					'currency_id': self.currency_id.id,
					'quantity': qty,
					'company_id': self.company_id.id,
					'fecha_done': lineas.date or recepcion.date_done,
				}
				self.import_line_id += self.env['import.product.mega.line.purchase'].new(vals)

	@api.depends('import_line_id.price_subtotal','import_line_id.price_tax','currency_id')
	def _amount_all(self):
		for order in self:
			amount_untaxed = amount_tax = 0.0
			for line in order.import_line_id:
				amount_untaxed += line.price_subtotal
				amount_tax += line.price_tax
			order.update({
				'amount_untaxed': order.currency_id.round(amount_untaxed),
				'amount_tax': order.currency_id.round(amount_tax),
				'amount_total': amount_untaxed + amount_tax,
			})

	@api.depends('import_gsto_id.amount_hnl')
	def _amount_gasto(self):
		for order in self:
			amount_untaxed = 0.0
			for line in order.import_gsto_id:
				amount_untaxed += line.amount_hnl
			order.update({
				'amount_total_gasto': amount_untaxed,
			})
			for line in order.import_gsto_id:
				line.update({'porcentaje': line.amount_hnl / amount_untaxed if amount_untaxed else 0.0})
	
class LinePurchaseImport(models.Model):
	_name = 'import.product.mega.line.purchase'
	_description = "descripcion de detalles de la ponderación"

	import_product_id = fields.Many2one('import.product.mega', string='Impor Product Reference', index=True, required=True, ondelete='cascade')
	name = fields.Text(string='Descripción', required=True)
	origin = fields.Char(string='Source Document', help="Reference of the document that produced this invoice.")
	product_id = fields.Many2one('product.template', string='Producto', ondelete='restrict', index=True)
	price_unit = fields.Float(string='Unit Price', required=True, digits='P.U.')

	price_subtotal = fields.Monetary(string='Subtotal', store=True)
	price_total = fields.Monetary(string='Total', store=True)
	price_tax = fields.Float(string='ISV', store=True)

	fecha_done = fields.Datetime(string='Fecha Validado',)
	quantity = fields.Float(string='Cantidad', digits='Product Unit of Measure', required=True, default=1)

	taxes_id = fields.Many2many('account.tax', string='ISV', domain=['|', ('active', '=', False), ('active', '=', True)])
	company_id = fields.Many2one('res.company', string='Compañia', related='import_product_id.company_id', store=True, readonly=True, compute_sudo=False)
	currency_id = fields.Many2one('res.currency', related='import_product_id.currency_id', readonly=True, compute_sudo=False)

class LinePurchaseImport(models.Model):
	_name = 'import.product.mega.line.gasto'
	_description = "descripcion de gastos de la ponderación"

	import_product_id = fields.Many2one('import.product.mega', string='Impor Product Reference', index=True, required=True, ondelete='cascade')
	gasto_id = fields.Many2one('import.gasto.mega', 'Gasto')
	name = fields.Char('Descripción')
	amount = fields.Monetary('Monto', required=True,)
	amount_hnl = fields.Float('Monto')
	currency_id = fields.Many2one('res.currency', 'Moneda', required=True, default=lambda self: self.env.company.currency_id.id)
	porcentaje = fields.Float(string='%') 
		
	@api.onchange('amount','currency_id','import_product_id')
	def _onchange_amount(self):
		for line in self:
			parent = line.import_product_id
			company = parent.company_id or line.env.company
			target = parent.currency_id or company.currency_id
			if line.currency_id:
				line.amount_hnl = line.currency_id._convert(
					line.amount, target, company, parent.date or fields.Date.context_today(line))
			else:
				line.amount_hnl = 0.0
