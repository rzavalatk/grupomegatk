# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import datetime, date
import logging

_logger = logging.getLogger(__name__)

TYPE2JOURNAL = {
    'out_invoice': 'sale',
    'in_invoice': 'purchase',
    'out_refund': 'sale',
    'in_refund': 'purchase',
}

class AccountMove(models.Model):
    _inherit = "account.move"

    @api.depends("company_id")
    def _default_fiscal_validated(self, company_id):
        if company_id:
            fiscal_sequence_ids = self.env["sar.authorization.code"].search(
                [('company_id', '=', company_id), ('active', '=', True)])
            if fiscal_sequence_ids:
                return True
            else:
                return False

    @api.depends('line_ids.price_subtotal', 'line_ids.price_total',
                 'currency_id', 'company_id', 'invoice_date', 'move_type', 'date')
    def _compute_price_total_vt(self):
        descuento = 0
        exento = 0
        gravado = 0
        subtotal = 0
        isv = 0
        for line in self.line_ids:
            descuento = descuento + \
                ((line.price_unit * line.quantity) * (line.discount / 100))
            subtotal = subtotal + line.price_subtotal
            for tax in line.tax_ids:  # Iterar sobre los impuestos aplicados en la línea
                isv = isv + tax.amount

                if tax.amount == 0:
                    exento = exento + line.price_subtotal
                else:
                    gravado = gravado + line.price_subtotal

        #self.descuento = descuento
        self.exento = exento
        #self.gravado = gravado

    @api.depends("journal_id")
    def _default_sequence(self, journal_id):
        flag = 0
        domain = [
            ('is_fiscal_sequence', '=', True),
            ('active', '=', True),
            ('journal_id', '=', journal_id),
            '|',
            ('code', '=', self.move_type),
            ('code', '=', 'in_refund'),
            
        ]
        sequence = self.env['ir.sequence'].search(domain)
        for count in sequence:
            flag += 1
        if flag == 1:
            return self.env['ir.sequence'].search(domain)

    @api.onchange('sequence_ids')
    def _compute_internal_number(self):
        # Outgoing fiscal numbers are assigned at actual posting, not while
        # editing or discarding a draft. Retain a legacy number already issued.
        for inv in self:
            if inv.move_type == 'in_invoice' and not inv.internal_number and inv.sequence_ids:
                inv.internal_number = inv.sequence_ids.next_by_id()

    def _sar_validate_post_sequence(self):
        self.ensure_one()
        self.check_access('write')
        sequence = self.sequence_ids
        if not sequence:
            raise UserError(_('Select a fiscal sequence before posting.'))
        sequence.check_access('read')
        # Serialize validation/allocation for this sequence without changing
        # its access policy or allowing the caller to alter its configuration.
        sequence.flush_recordset()
        self.env.cr.execute(
            'SELECT id FROM ir_sequence WHERE id = %s FOR UPDATE', (sequence.id,))
        sequence.invalidate_recordset()
        if (not sequence.active or not sequence.is_fiscal_sequence
                or sequence.journal_id != self.journal_id
                or (sequence.company_id and sequence.company_id != self.company_id)
                or sequence.code != self.move_type):
            raise UserError(_('The fiscal sequence does not match the active company, journal or document type.'))
        if sequence.user_ids and self.env.user not in sequence.user_ids:
            raise UserError(_('You are not authorized to use this fiscal sequence.'))
        today = fields.Date.context_today(self)
        invoice_date = self.invoice_date or today
        if not sequence.expiration_date or max(today, invoice_date) > sequence.expiration_date:
            raise UserError(_('The fiscal sequence has expired or has no expiration date.'))
        regimes = sequence.fiscal_sequence_regime_ids.filtered(
            lambda r: r.actived and r.journal_id == self.journal_id
            and r.authorization_code_id.active
            and r.authorization_code_id.company_id == self.company_id
            and r.authorization_code_id.name == sequence.cai)
        if len(regimes) != 1:
            raise UserError(_('Select a sequence linked to exactly one active fiscal authorization.'))
        regime = regimes[0]
        authorization = regime.authorization_code_id
        if (invoice_date < authorization.start_date
                or max(today, invoice_date) > authorization.expiration_date):
            raise UserError(_('The fiscal authorization is outside its valid dates or has expired.'))
        # The existing SAR wizard creates fixed-range fiscal numbering, not
        # date range sequences. Do not silently apply a different counter.
        if sequence.use_date_range or not sequence.cai:
            raise UserError(_('The fiscal sequence configuration is not supported.'))
        lower = max(sequence.min_value, regime._from)
        upper = min(sequence.max_value, regime._to)
        if not lower or lower > upper:
            raise UserError(_('The fiscal range is invalid.'))
        if self.internal_number:
            self._sar_validate_fiscal_number(sequence, self.internal_number, lower, upper)
        elif not lower <= sequence.number_next_actual <= upper:
            raise UserError(_('The range of fiscal sequence numbers is finished or invalid.'))
        return sequence, lower, upper

    def _sar_validate_fiscal_number(self, sequence, number, lower, upper):
        self.ensure_one()
        prefix, suffix = sequence._get_prefix_suffix()
        end = -len(suffix) if suffix else None
        digits = number[len(prefix):end]
        if (not number.startswith(prefix) or not number.endswith(suffix)
                or not digits.isascii() or not digits.isdigit()
                or not lower <= int(digits) <= upper
                or sequence.get_next_char(int(digits)) != number):
            raise UserError(_('The fiscal number is outside the authorized range.'))
        # A reserved legacy number must already have been issued by the
        # counter. Do not accept arbitrary numbers set on a draft.
        if int(digits) >= sequence.number_next_actual:
            raise UserError(_('The fiscal number has not been issued by the sequence.'))
        self.flush_model(['company_id', 'internal_number', 'move_type'])
        self.env.cr.execute(
            """SELECT 1 FROM account_move
               WHERE company_id = %s AND internal_number = %s AND id != %s
                 AND move_type IN ('out_invoice', 'out_refund')
               LIMIT 1""", (self.company_id.id, number, self.id))
        if self.env.cr.fetchone():
            raise UserError(_('The fiscal number is already assigned to another document.'))

    def _post(self, soft=True):
        # Odoo 20 posts through _post, including scheduled invoices.
        # Future moves marked for auto-post must not consume a number now.
        today = fields.Date.context_today(self)
        candidates = self.filtered(
            lambda m: m.state == 'draft' and m.move_type in ('out_invoice', 'out_refund')
            and (m.fiscal_control or m.sequence_ids)
            and (not soft or m.date <= today))
        # Stable lock order across batch invoices, especially with multiple
        # authorized sequences, avoids locking them in conflicting orders.
        needed = {}
        for move in candidates.sorted(lambda m: (m.sequence_ids.id or 0, m.id)):
            sequence, lower, upper = move._sar_validate_post_sequence()
            if not move.internal_number:
                count = needed.get(sequence.id, 0) + 1
                needed[sequence.id] = count
                # Check the entire batch before native posting or consuming a
                # standard counter, which PostgreSQL cannot roll back.
                if (sequence.number_increment <= 0
                        or sequence.number_next_actual + (count - 1) * sequence.number_increment > upper):
                    raise UserError(_('The range of fiscal sequence numbers cannot cover the posting batch.'))
        posted = super()._post(soft=soft)
        # Allocate only after native posting checks succeed; any exception
        # still rolls the accounting transaction back. Standard sequences
        # can have gaps on rollback; existing implementation is not changed.
        for move in (posted & candidates).sorted(lambda m: (m.sequence_ids.id or 0, m.id)):
            sequence, lower, upper = move._sar_validate_post_sequence()
            if not move.internal_number:
                number = sequence.next_by_id()
                sequence.invalidate_recordset(['number_next_actual', 'number_next'])
                move._sar_validate_fiscal_number(sequence, number, lower, upper)
                move.internal_number = number
        return posted

    fiscal_control = fields.Boolean(
        'Fiscal Control', help='If is a Fiscal Document')
    price_total_total_text = fields.Char(
        "price_total", compute='get_totalt', default='Cero')
    # Unique number of the invoice, computed automatically when the invoice is created
    internal_number = fields.Char(string='Número interno', default=False,
                                  help="Unique number of the invoice, computed automatically when the invoice is created.", copy=False)
    #sequence_ids = fields.Many2one("ir.sequence", "Número Fiscal",
     #                              domain="[('is_fiscal_sequence', '=',True),('active', '=', True), '|',('code','=', move_type),('code','=', 'in_refund'),('journal_id', '=', journal_id), '|', ('user_ids','=',False),('user_ids','in', user_id.id)]")
    sequence_ids = fields.Many2one("ir.sequence", "Número Fiscal",
                                   domain="['&', ['is_fiscal_sequence','=',True], ['active','=',True]]")
    x_compra_exenta = fields.Char("Orden de compra exenta", default="N/A")
    x_registro_exonerado = fields.Char("Registro exonerado", default="N/A")
    x_registro_sag = fields.Char("Registro del SAG", default="N/A")
    x_registro_diplomatico = fields.Char("N° Diplomático", default="N/A")
    x_solicitud_compra_exenta = fields.Char("N° Solicitud Orden de Compra Exenta", default="N/A")
    
    x_comision = fields.Selection(
        [('1', 'SI'), ('2', 'NO')], string='Comisión Pagada', required=True, default='2')
    descuento = fields.Monetary(
        string='Descuento', store=True, readonly=True, compute='_compute_price_total_vt')
    exento = fields.Monetary(string='Exento', store=True,
                             readonly=True, compute='_compute_price_total_vt')
    gravado = fields.Monetary(
        string='Gravado', store=True, readonly=True, compute='_compute_price_total_vt')

    @api.depends('journal_id')
    def get_totalt(self):
        self.price_total_total_text = ''

        if self.currency_id:
            self.price_total_total_text = self.to_word(
                self.amount_total, self.currency_id.name)
        else:
            self.price_total_total_text = self.to_word(
                self.amount_totall, self.user_id.company_id.currency_id.name)
        return True   
    
    def to_word(self, number, mi_moneda):
        valor = number
        number = int(number)
        centavos = int((round(valor-number, 2)) * 100)
        UNIDADES = (
            '',
            'UN ',
            'DOS ',
            'TRES ',
            'CUATRO ',
            'CINCO ',
            'SEIS ',
            'SIETE ',
            'OCHO ',
            'NUEVE ',
            'DIEZ ',
            'ONCE ',
            'DOCE ',
            'TRECE ',
            'CATORCE ',
            'QUINCE ',
            'DIECISEIS ',
            'DIECISIETE ',
            'DIECIOCHO ',
            'DIECINUEVE ',
            'VEINTE '
        )

        DECENAS = (
            'VENTI',
            'TREINTA ',
            'CUARENTA ',
            'CINCUENTA ',
            'SESENTA ',
            'SETENTA ',
            'OCHENTA ',
            'NOVENTA ',
            'CIEN ')

        CENTENAS = (
            'CIENTO ',
            'DOSCIENTOS ',
            'TRESCIENTOS ',
            'CUATROCIENTOS ',
            'QUINIENTOS ',
            'SEISCIENTOS ',
            'SETECIENTOS ',
            'OCHOCIENTOS ',
            'NOVECIENTOS '
        )
        MONEDAS = (
            {'country': u'Colombia', 'currency': 'COP', 'singular': u'PESO COLOMBIANO',
                'plural': u'PESOS COLOMBIANOS', 'symbol': u'$'},
            {'country': u'Honduras', 'currency': 'HNL',
                'singular': u'Lempira', 'plural': u'Lempiras', 'symbol': u'L'},
            {'country': u'Estados Unidos', 'currency': 'USD',
                'singular': u'DÓLAR', 'plural': u'DÓLARES', 'symbol': u'US$'},
            {'country': u'Europa', 'currency': 'EUR',
                'singular': u'EURO', 'plural': u'EUROS', 'symbol': u'€'},
            {'country': u'México', 'currency': 'MXN', 'singular': u'PESO MEXICANO',
                'plural': u'PESOS MEXICANOS', 'symbol': u'$'},
            {'country': u'Perú', 'currency': 'PEN', 'singular': u'NUEVO SOL',
                'plural': u'NUEVOS SOLES', 'symbol': u'S/.'},
            {'country': u'Reino Unido', 'currency': 'GBP',
                'singular': u'LIBRA', 'plural': u'LIBRAS', 'symbol': u'£'}
        )
        if mi_moneda != None:
            try:
                moneda = list(
                    filter(lambda x: x['currency'] == mi_moneda, MONEDAS))
                moneda = moneda[0]
                if number < 2:
                    moneda = moneda['singular']
                else:
                    moneda = moneda['plural']
            except:
                return "Tipo de moneda inválida"
        else:
            moneda = ""

        converted = ''
        if not (0 < number < 999999999):
            return 'No es posible convertir el numero a letras'

        number_str = str(number).zfill(9)
        millones = number_str[:3]
        miles = number_str[3:6]
        cientos = number_str[6:]

        if(millones):
            if(millones == '001'):
                converted += 'UN MILLON '
            elif(int(millones) > 0):
                converted += '%sMILLONES ' % self.convert_group(millones)

        if(miles):
            if(miles == '001'):
                converted += 'MIL '
            elif(int(miles) > 0):
                converted += '%sMIL ' % self.convert_group(miles)

        if(cientos):
            if(cientos == '001'):
                converted += 'UN '
            elif(int(cientos) > 0):
                converted += '%s ' % self.convert_group(cientos)
        converted += moneda + ' '
        if(centavos) > 0:
            converted += "con %2i/100 Centavos" % centavos
        return converted.title()

    def convert_group(self, n):
        UNIDADES = (
            '',
            'UN ',
            'DOS ',
            'TRES ',
            'CUATRO ',
            'CINCO ',
            'SEIS ',
            'SIETE ',
            'OCHO ',
            'NUEVE ',
            'DIEZ ',
            'ONCE ',
            'DOCE ',
            'TRECE ',
            'CATORCE ',
            'QUINCE ',
            'DIECISEIS ',
            'DIECISIETE ',
            'DIECIOCHO ',
            'DIECINUEVE ',
            'VEINTE '
        )
        DECENAS = (
            'VEINTI',
            'TREINTA ',
            'CUARENTA ',
            'CINCUENTA ',
            'SESENTA ',
            'SETENTA ',
            'OCHENTA ',
            'NOVENTA ',
            'CIEN '
        )

        CENTENAS = (
            'CIENTO ',
            'DOSCIENTOS ',
            'TRESCIENTOS ',
            'CUATROCIENTOS ',
            'QUINIENTOS ',
            'SEISCIENTOS ',
            'SETECIENTOS ',
            'OCHOCIENTOS ',
            'NOVECIENTOS '
        )
        MONEDAS = (
            {'country': u'Colombia', 'currency': 'COP', 'singular': u'PESO COLOMBIANO',
                'plural': u'PESOS COLOMBIANOS', 'symbol': u'$'},
            {'country': u'Honduras', 'currency': 'HNL',
                'singular': u'Lempira', 'plural': u'Lempiras', 'symbol': u'L'},
            {'country': u'Estados Unidos', 'currency': 'USD',
                'singular': u'DÓLAR', 'plural': u'DÓLARES', 'symbol': u'US$'},
            {'country': u'Europa', 'currency': 'EUR',
                'singular': u'EURO', 'plural': u'EUROS', 'symbol': u'€'},
            {'country': u'México', 'currency': 'MXN', 'singular': u'PESO MEXICANO',
                'plural': u'PESOS MEXICANOS', 'symbol': u'$'},
            {'country': u'Perú', 'currency': 'PEN', 'singular': u'NUEVO SOL',
                'plural': u'NUEVOS SOLES', 'symbol': u'S/.'},
            {'country': u'Reino Unido', 'currency': 'GBP',
                'singular': u'LIBRA', 'plural': u'LIBRAS', 'symbol': u'£'}
        )
        output = ''

        if(n == '100'):
            output = "CIEN "
        elif(n[0] != '0'):
            output = CENTENAS[int(n[0]) - 1]

        k = int(n[1:])
        if(k <= 20):
            output += UNIDADES[k]
        else:
            if((k > 30) & (n[2] != '0')):
                output += '%sY %s' % (DECENAS[int(n[1]) - 2],
                                      UNIDADES[int(n[2])])
            else:
                output += '%s%s' % (DECENAS[int(n[1]) - 2],
                                    UNIDADES[int(n[2])])

        return output

    def addComa(self, snum):
        s = snum
        i = s.index('.')  # Se busca la posición del punto decimal
        while i > 3:
            i = i - 3
            s = s[:i] + ',' + s[i:]
        return s

    @api.model_create_multi
    def create(self, vals_list):
        """Crear moves soportando creación múltiple en Odoo 18.

        Aplica la lógica fiscal sobre cada diccionario de valores.
        """
        if isinstance(vals_list, dict):
            vals_list = [vals_list]

        default_move_type = self.default_get(['move_type']).get('move_type') or 'entry'
        for vals in vals_list:
            # A general journal entry is not a fiscal document. Treasury and
            # loan accountants must not need access to CAI configuration merely
            # to create an internal accounting entry. Preserve fiscal handling
            # for all other document types, including context defaults.
            if (vals.get('move_type') or default_move_type) == 'entry':
                vals['fiscal_control'] = False
                vals['sequence_ids'] = False
                continue
            if not vals.get("sequence_ids"):
                vals["fiscal_control"] = 0
                vals["sequence_ids"] = 0
                if vals.get("company_id"):
                    vals["fiscal_control"] = self._default_fiscal_validated(vals.get("company_id"))
                else:
                    company_id = self.env["res.users"].browse(vals.get("user_id")).company_id.id
                    vals["fiscal_control"] = self._default_fiscal_validated(company_id)

                if vals.get("journal_id") and not vals["fiscal_control"]:
                    company_id = self.env["account.journal"].browse(vals.get("journal_id")).company_id.id
                    vals["fiscal_control"] = self._default_fiscal_validated(company_id)

                if vals["fiscal_control"] and vals.get("journal_id"):
                    flag = 0
                    domain = [
                        ('is_fiscal_sequence', '=', True),
                        ('active', '=', True),
                        ('journal_id', '=', vals.get("journal_id")),
                        ('code', '=', vals.get("move_type"))]
                    sequence = self.env["ir.sequence"].search(domain)
                    for count in sequence:
                        flag += 1
                    if flag == 1:
                        vals["sequence_ids"] = self.env['ir.sequence'].search(domain).id

        moves = super(AccountMove, self).create(vals_list)
        return moves

    @api.onchange('journal_id')
    def _onchange_journal_inh(self):
        if self.move_type == 'entry':
            self.fiscal_control = False
            self.sequence_ids = False
            return
        self.fiscal_control = self._default_fiscal_validated(
            self.company_id.id)
        self.sequence_ids = self._default_sequence(self.journal_id.id)

    @api.onchange("company_id")
    def onchange_company_id(self):
        if self.move_type == 'entry':
            self.fiscal_control = False
            self.sequence_ids = False
            return
        flag = 0
        fiscal_sequence_ids = self.env["sar.authorization.code"].search(
            [('company_id', '=', self.company_id.id), ('active', '=', True)])
        company = self.env["res.company"].search([('id', '>', 0)])
        for count in company:
            flag += 1
        if fiscal_sequence_ids:
            self.fiscal_control = True
        else:
            self.fiscal_control = False
        # TODO: Revisar este tema de onchange por lo momentos se dejara por defecto como viene
        # if flag > 1:
        #    domain = [
        #        ('type', '=', self.type),
        #        ('company_id', '=', self.company_id.id),
        #    ]
        #    self.journal_id = self.env['account.journal'].search(domain).id

    @api.onchange('cash_rounding_id', 'invoice_line_ids', 'tax_line_ids', 'price_total_total')
    def _onchange_cash_rounding_vt(self):
        descuento = 0
        exento = 0
        gravado = 0
        for line in self.invoice_line_ids:
            descuento = descuento + \
                ((line.price_unit * line.quantity) * (line.discount / 100))
            if line.tax_ids.amount == 0:
                exento = exento + line.price_subtotal
            else:
                gravado = gravado + line.price_subtotal

        self.descuento = descuento
        self.exento = exento
        self.gravado = gravado
