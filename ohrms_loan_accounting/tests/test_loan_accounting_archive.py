from odoo import Command,fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import UserError
from odoo.tests import tagged


@tagged('post_install','-at_install')
class TestLoanAccountingArchive(AccountTestInvoicingCommon):
    def test_historical_account_link_immutable_native_moves_untouched(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        company=self.env.company
        # Create only synthetic fixture data as HR/admin; accounting rights remain unchanged.
        employee=self.env['hr.employee'].sudo().create({'name':'QA historic payroll accounting','company_id':company.id})
        self.env.cr.execute("INSERT INTO hr_loan (name,employee_id,company_id,currency_id,payment_date,loan_amount,total_amount,total_paid_amount,balance_amount,state) VALUES ('QA ledger link',%s,%s,%s,current_date,1500,1500,500,1000,'approve') RETURNING id",(employee.id,company.id,company.currency_id.id))
        loan=self.env.cr.fetchone()[0]
        debit=self.company_data['default_account_expense'];credit=self.company_data['default_account_revenue'];journal=self.company_data['default_journal_misc']
        move=self.env['account.move'].create({'move_type':'entry','journal_id':journal.id,'date':fields.Date.today(),'line_ids':[Command.create({'name':'QA native debit','account_id':debit.id,'debit':50}),Command.create({'name':'QA native credit','account_id':credit.id,'credit':50})]})
        self.assertEqual(move.state,'draft')
        line=move.line_ids.filtered(lambda l:l.debit>0)
        self.env.cr.execute('UPDATE account_move_line SET loan_id=%s WHERE id=%s',(loan,line.id));line.invalidate_recordset(['loan_id'])
        self.assertEqual(line.sudo().loan_id.id,loan)
        with self.assertRaises(UserError):line.write({'loan_id':False})
        with self.assertRaises(UserError):line.unlink()
        with self.assertRaises(UserError):self.env['account.move.line'].create({'loan_id':loan})
        line.write({'name':'QA permitted native edit'})
        self.assertEqual(line.name,'QA permitted native edit')
        self.assertEqual(line.sudo().loan_id.id,loan)
        self.assertEqual(move.state,'draft')
