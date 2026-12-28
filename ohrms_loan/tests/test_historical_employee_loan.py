from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase,tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestHistoricalEmployeeLoan(TransactionCase):
    def test_legacy_loan_company_and_role_isolation(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        a=self.env.company
        b=self.env['res.company'].create({'name':'QA payroll loan B'})
        own=new_test_user(self.env,login='qa_old_loan_own',groups='base.group_user',company_id=a.id,company_ids=[Command.set(a.ids)])
        manager=new_test_user(self.env,login='qa_old_loan_hr',groups='base.group_user,hr.group_hr_manager,base.group_multi_company',company_id=a.id,company_ids=[Command.set([a.id,b.id])])
        e=self.env['hr.employee'].create({'name':'QA Loan own','company_id':a.id,'user_id':own.id})
        p=self.env['hr.employee'].create({'name':'QA Loan peer','company_id':a.id})
        f=self.env['hr.employee'].with_company(b).create({'name':'QA Loan foreign','company_id':b.id})
        rows=[]
        for label,employee,company in [('own',e,a),('peer',p,a),('foreign',f,b),('unknown',e,False),('conflict',f,a)]:
            self.env.cr.execute("INSERT INTO hr_loan (name,employee_id,company_id,currency_id,date,payment_date,installment,loan_amount,total_amount,total_paid_amount,balance_amount,state) VALUES (%s,%s,%s,%s,current_date,current_date,4,1000,1000,250,750,'waiting_approval_2') RETURNING id",('QA '+label,employee.id,company.id if company else None,a.currency_id.id))
            rows.append(self.env.cr.fetchone()[0])
        lines=[]
        for loan,employee in [(rows[0],e),(rows[1],p),(rows[2],f),(rows[3],e),(rows[0],f)]:
            self.env.cr.execute("INSERT INTO hr_loan_line (loan_id,employee_id,date,amount,paid) VALUES (%s,%s,current_date,250,true) RETURNING id",(loan,employee.id));lines.append(self.env.cr.fetchone()[0])
        him=self.env['hr.loan'].with_user(own).with_company(a)
        hr=self.env['hr.loan'].with_user(manager).with_context(allowed_company_ids=[a.id,b.id])
        self.assertEqual(him.search([('id','in',rows)]).ids,rows[:1])
        self.assertEqual(set(hr.search([('id','in',rows)]).ids),set(rows[:2]))
        self.assertEqual(hr.with_company(b).search([('id','in',rows)]).ids,rows[2:3])
        line=self.env['hr.loan.line'].with_user(manager).with_context(allowed_company_ids=[a.id,b.id])
        self.assertEqual(set(line.search([('id','in',lines)]).ids),set(lines[:2]))
        self.assertEqual(self.env['hr.loan.line'].with_user(own).with_company(a).search([('id','in',lines)]).ids,lines[:1])
        with self.assertRaises(AccessError): him.browse(rows[1]).read(['balance_amount'])
        op=hr.browse(rows[0]);self.assertEqual((op.loan_amount,op.total_amount,op.total_paid_amount,op.balance_amount),(1000,1000,250,750))
        self.assertEqual(op.state,'waiting_approval_2')
        before=self.env['account.move'].search_count([])
        for action in (op.action_approve,op.action_double_approve,op.action_compute_installment,op.unlink,lambda:op.write({'state':'approve'}),lambda:line.browse(lines[0]).action_paid_amount('QA'),lambda:self.env['hr.payslip.input'].create({'loan_line_id':lines[0]})):
            with self.assertRaises(UserError):action()
        self.assertEqual(self.env['account.move'].search_count([]),before)
        self.assertEqual(op.balance_amount,750)
        self.assertTrue(self.env['hr.loan.line'].browse(lines[0]).paid)
