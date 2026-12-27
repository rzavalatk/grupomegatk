from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import SQL
from odoo.addons.account.models.account_move import PAYMENT_STATE_SELECTION


class AccountInvoiceReport(models.Model):
    _name = "account.move.report.line"
    _description = "Productos vendidos"
    _auto = False
    _rec_name = "date"
    _order = "date desc"

    number = fields.Char('Factura #', readonly=True)
    date = fields.Date(readonly=True, string="Fecha")
    product_id = fields.Many2one('product.product', string='Producto', readonly=True)
    marca_id = fields.Many2one('product.marca', string='Marca', readonly=True)
    product_qty = fields.Float(string='Cantidad', readonly=True)
    costo = fields.Float(string='Costo nacionalizado actual', readonly=True)
    uom_name = fields.Char(string='Reference Unit of Measure', readonly=True)
    payment_term_id = fields.Many2one('account.payment.term', string='Payment Terms', readonly=True)
    fiscal_position_id = fields.Many2one('account.fiscal.position', string='Fiscal Position', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Currency', readonly=True)
    categ_id = fields.Many2one('product.category', string='Product Category', readonly=True)
    journal_id = fields.Many2one('account.journal', string='Journal', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Cliente', readonly=True)
    commercial_partner_id = fields.Many2one('res.partner', string='Partner Company', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    invoice_user_id = fields.Char(string='Responsable', readonly=True)
    sales_team_id = fields.Integer(string='Sales Team ID', readonly=True)
    sales_team_name = fields.Char(string='Canal de ventas', compute='_compute_sales_team_name',
                                  search='_search_sales_team_name')
    price_total = fields.Float(string='Subtotal (signo legado)', readonly=True)
    net_price_total = fields.Float(string='Subtotal neto (moneda documento)', readonly=True)
    user_currency_price_total = fields.Float(string='Total Without Tax in Currency', compute='_compute_amounts_in_user_currency')
    price_average = fields.Float(string='P.U.', readonly=True, aggregator='avg')
    user_currency_price_average = fields.Float(string='Average Price in Currency', compute='_compute_amounts_in_user_currency')
    currency_rate = fields.Float(string='Currency Rate', readonly=True, aggregator='avg', groups='base.group_multi_currency')
    nbr = fields.Integer(string='Line Count', readonly=True)
    invoice_origin = fields.Many2one('account.move', readonly=True)
    move_type = fields.Selection([
        ('out_invoice', 'Customer Invoice'), ('in_invoice', 'Vendor Bill'),
        ('out_refund', 'Customer Credit Note'), ('in_refund', 'Vendor Credit Note'),
    ], readonly=True)
    state = fields.Selection([('draft','Draft'), ('posted','Posted'), ('cancel','Cancelled')], readonly=True)
    payment_state = fields.Selection(selection=PAYMENT_STATE_SELECTION, string='Payment Status', readonly=True)
    invoice_date_due = fields.Date(string='Due Date', readonly=True)
    account_id = fields.Many2one('account.account', string='Receivable/Payable Account', readonly=True,
                                 compute='_compute_receivable_payable_account')
    account_line_id = fields.Many2one('account.account', string='Revenue/Expense Account', readonly=True)
    partner_bank_id = fields.Many2one('res.partner.bank', string='Bank Account', readonly=True)
    amount_residual = fields.Float(string='Due Amount (company currency)', readonly=True)
    user_currency_residual = fields.Float(string='Total Residual', compute='_compute_amounts_in_user_currency')
    country_id = fields.Many2one('res.country', string="Partner Company's Country", readonly=True)
    account_analytic_id = fields.Many2one('account.analytic.account', string='Analytic Account',
                                         groups='analytic.group_analytic_accounting', readonly=True)
    amount_total = fields.Float(string='Total (company currency)', readonly=True)

    @api.depends('sales_team_id')
    def _compute_sales_team_name(self):
        # No sudo fallback: an accounting report cannot reveal inaccessible CRM team names.
        try:
            teams = self.env['crm.team'].search([('id', 'in', self.mapped('sales_team_id'))])
            names = {team.id: team.name for team in teams}
        except AccessError:
            names = {}
        for record in self:
            record.sales_team_name = names.get(record.sales_team_id, '')

    @api.depends('invoice_origin')
    def _compute_receivable_payable_account(self):
        # Read the native payment-term lines with the caller's permissions.
        # A report row must not expose an inaccessible accounting line.
        accounts = {}
        try:
            terms = self.env['account.move.line'].search([
                ('move_id', 'in', self.mapped('invoice_origin').ids),
                ('display_type', '=', 'payment_term'),
            ], order='date_maturity, id')
            for line in terms:
                accounts.setdefault(line.move_id.id, line.account_id)
        except AccessError:
            accounts = {}
        for record in self:
            record.account_id = accounts.get(record.invoice_origin.id, False)

    def _search_sales_team_name(self, operator, value):
        Team = self.env['crm.team']
        try:
            teams = Team.search([('name', operator, value)])
        except AccessError:
            teams = Team.browse()
        return [('sales_team_id', 'in', teams.ids)]

    @api.depends('currency_id', 'company_id', 'date', 'price_total', 'price_average', 'amount_residual')
    @api.depends_context('uid', 'company')
    def _compute_amounts_in_user_currency(self):
        target = self.env.user.company_id.currency_id
        for rec in self:
            day = rec.date or fields.Date.context_today(rec)
            company = rec.company_id
            source = rec.currency_id or company.currency_id
            rec.user_currency_price_total = source._convert(rec.price_total, target, company, day)
            rec.user_currency_price_average = source._convert(rec.price_average, target, company, day)
            rec.user_currency_residual = company.currency_id._convert(rec.amount_residual, target, company, day)

    def read(self, fields=None, load='_classic_read'):
        # A query-backed report has no persistent row for a forbidden line.
        # Explicitly check search visibility before reading any cached values.
        if self and not self.env.su:
            visible_ids = set(self.search([('id', 'in', self.ids)]).ids)
            if visible_ids != set(self.ids):
                raise AccessError("No tiene permiso para consultar todas las líneas del reporte.")
        return super().read(fields=fields, load=load)

    @property
    def _table_sql(self):
        # Follow Odoo 20's native invoice statistics query structure, but keep
        # normal account.move.line access and company rules (no sudo search).
        Line = self.env['account.move.line']
        Line.check_access('read')
        query = Line._search([
            ('move_type', 'in', self._fields['move_type'].get_values(self.env)),
            ('company_id', 'in', self.env.companies.ids),
            ('account_id', '!=', False), ('display_type', '=', 'product'),
        ])
        table = query.table
        move = table.move_id
        product = table.product_id
        template = product.product_tmpl_id
        query.add_where(SQL("%s = %s", move.company_id, table.company_id))
        sign_qty = SQL("CASE WHEN %s IN ('in_invoice','out_refund') THEN -1 ELSE 1 END", move.move_type)
        legacy_sign = SQL("CASE WHEN %s IN ('in_invoice','in_refund') THEN -1 ELSE 1 END", move.move_type)
        ratio = SQL("(COALESCE(%s, 1) / NULLIF(COALESCE(%s, 1), 0.0))",
                    table.product_uom_id.factor, product.uom_id.factor)
        ref_qty = SQL("%s * COALESCE(%s, 1)", table.quantity, ratio)
        rate = SQL("COALESCE(NULLIF(%s, 0.0), 1.0)", move.invoice_currency_rate)
        # Allocate the invoice-level residual equally across its reportable
        # product lines, rather than counting tax or receivable lines again.
        line_count = SQL("""(SELECT count(*) FROM account_move_line
            WHERE move_id = %s AND display_type = 'product' AND account_id IS NOT NULL)""", move.id)
        return query.subselect(
            table.id,
            SQL("%s AS number", move.name), SQL("%s AS date", move.invoice_date),
            SQL("%s AS product_id", table.product_id),
            SQL("%s AS marca_id", template.marca_id),
            SQL("%s * %s AS product_qty", ref_qty, sign_qty),
            SQL("CASE WHEN %s > 0 THEN %s ELSE 0 END AS costo", template.x_costo_real, template.x_costo_real),
            SQL("%s AS uom_name", product.uom_id.name),
            SQL("%s AS payment_term_id", move.invoice_payment_term_id),
            SQL("%s AS fiscal_position_id", move.fiscal_position_id),
            SQL("%s AS currency_id", move.currency_id),
            SQL("%s AS categ_id", template.categ_id),
            SQL("%s AS journal_id", move.journal_id),
            SQL("%s AS partner_id", move.partner_id),
            SQL("%s AS commercial_partner_id", move.commercial_partner_id),
            SQL("%s AS company_id", move.company_id),
            SQL("COALESCE(%s, '') AS invoice_user_id", move.invoice_user_id.partner_id.name),
            SQL("%s AS sales_team_id", move.team_id),
            # Preserve the legacy report's gross sign for credit note rows;
            # provide a separate explicit signed metric for net analysis.
            SQL("%s * %s AS price_total", table.price_subtotal, legacy_sign),
            SQL("%s * %s AS net_price_total", table.price_subtotal, sign_qty),
            SQL("COALESCE(ABS(%s) / NULLIF(%s, 0), 0.0) AS price_average", table.price_subtotal, ref_qty),
            SQL("%s AS currency_rate", rate), SQL("1 AS nbr"),
            SQL("%s AS invoice_origin", move.id),
            SQL("%s AS move_type", move.move_type), SQL("%s AS state", move.state),
            SQL("%s AS payment_state", move.payment_state),
            SQL("%s AS invoice_date_due", move.invoice_date_due),
            SQL("%s AS account_line_id", table.account_id),
            SQL("%s AS partner_bank_id", move.partner_bank_id),
            SQL("COALESCE(%s / NULLIF(%s,0),0) AS amount_residual", move.amount_residual_signed, line_count),
            SQL("COALESCE(%s, %s) AS country_id", move.commercial_partner_id.country_id, move.partner_id.country_id),
            SQL("NULL::integer AS account_analytic_id"),
            SQL("%s * %s / %s AS amount_total", table.price_total, sign_qty, rate),
        )
