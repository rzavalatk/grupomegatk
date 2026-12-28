import logging
from odoo.tests import TransactionCase, tagged

_logger=logging.getLogger(__name__)
LEGACY_MODELS = {'hr.contract.advantage.template': ['name', 'code', 'lower_bound', 'upper_bound', 'default_value'], 'hr.contribution.register': ['company_id', 'partner_id', 'name', 'register_line_ids', 'note'], 'hr.payroll.structure': ['name', 'code', 'company_id', 'note', 'parent_id', 'children_ids', 'rule_ids'], 'hr.payslip': ['struct_id', 'name', 'number', 'employee_id', 'date_from', 'date_to', 'state', 'line_ids', 'company_id', 'worked_days_line_ids', 'input_line_ids', 'paid', 'note', 'contract_id', 'details_by_salary_rule_category_ids', 'credit_note', 'payslip_run_id', 'payslip_count'], 'hr.payslip.input': ['name', 'payslip_id', 'sequence', 'code', 'date_from', 'date_to', 'amount', 'contract_id'], 'hr.payslip.line': ['slip_id', 'salary_rule_id', 'employee_id', 'contract_id', 'rate', 'amount', 'quantity', 'total'], 'hr.payslip.run': ['name', 'slip_ids', 'state', 'date_start', 'date_end', 'credit_note'], 'hr.payslip.worked.days': ['name', 'payslip_id', 'sequence', 'code', 'number_of_days', 'number_of_hours', 'contract_id'], 'hr.rule.input': ['name', 'code', 'input_id'], 'hr.salary.rule': ['name', 'code', 'sequence', 'quantity', 'category_id', 'active', 'appears_on_payslip', 'parent_rule_id', 'company_id', 'condition_select', 'condition_range', 'condition_python', 'condition_range_min', 'condition_range_max', 'amount_select', 'amount_fix', 'amount_percentage', 'amount_python_compute', 'amount_percentage_base', 'child_ids', 'register_id', 'input_ids', 'note'], 'hr.salary.rule.category': ['name', 'code', 'parent_id', 'children_ids', 'note', 'company_id']}


@tagged('post_install','-at_install')
class TestNativePayrollBoundary(TransactionCase):
    def test_native_registry_boundary_without_legacy_payroll(self):
        self.assertTrue(self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'))
        module=self.env['ir.module.module']
        native=module.search([('name','=','hr_payroll')],limit=1)
        self.assertEqual(native.state,'installed')
        old=module.search([('name','in',['hr_payroll_community','ohrms_loan','ohrms_loan_accounting']),('state','=','installed')])
        self.assertFalse(old,'Do not install the competing legacy payroll definitions in this probe')
        for name in ('hr.payslip','hr.payslip.line','hr.salary.rule','hr.payroll.structure','hr.payslip.input'):
            self.assertIn(name,self.env.registry.models)
        self.assertIn('hr.version',self.env.registry.models)
        # Odoo 20 native payroll no longer exposes the old worked-days model.
        # Passing this probe confirms the migration blocker, not equivalence.
        self.assertNotIn('hr.payslip.worked.days',self.env.registry.models)
        _logger.warning('PAYROLL-GATE Legacy hr.payslip.worked.days absent; historical worked-day amounts and source links must be mapped before upgrade')
        slip=self.env['hr.payslip']
        for f in ('employee_id','company_id','date_from','date_to','state','line_ids'):
            self.assertIn(f,slip._fields)
        _logger.info('PAYROLL-LINKS %s',{f:(v.type,getattr(v,'comodel_name',None)) for f,v in slip._fields.items() if ('work' in f or 'day' in f or 'version' in f or 'contract' in f)})
        _logger.info('PAYROLL-RELATED-MODELS %s',sorted(n for n in self.env.registry.models if n.startswith(('hr.payslip','hr.payroll','hr.work.entry','hr.salary'))))
        # Produce a source-to-native metadata matrix, no employee data and no payroll/accounting operations.
        for name,old_fields in sorted(LEGACY_MODELS.items()):
            if name not in self.env.registry.models:
                _logger.info('PAYROLL-MAP %s NOT_PRESENT old=%s',name,','.join(sorted(old_fields)))
                continue
            native_fields=self.env[name]._fields
            shared=sorted(set(old_fields)&set(native_fields))
            missing=sorted(set(old_fields)-set(native_fields))
            critical={f:(native_fields[f].type,getattr(native_fields[f],'comodel_name',None),native_fields[f].required,native_fields[f].store) for f in shared if f.endswith('_id') or f in ('state','total','amount','quantity','rate','paid','code')}
            _logger.info('PAYROLL-MAP %s shared=%s missing=%s critical=%s',name,','.join(shared),','.join(missing),critical)
        for name in ('hr.version','hr.payslip','hr.payroll.structure','hr.payroll.structure.type','hr.payslip.input.type','hr.salary.rule','hr.payslip.line','hr.loan','hr.salary.attachment'):
            if name in self.env.registry.models:
                fields=self.env[name]._fields
                required={f:(v.type,getattr(v,'comodel_name',None),v.store) for f,v in fields.items() if v.required or f in ('version_id','contract_id','struct_id','employee_id','company_id','state','wage','amount','total','input_type_id','worked_days_line_ids','input_line_ids','salary_rule_id','move_id','struct_type_id','date_version')}
                _logger.info('PAYROLL-NATIVE %s %s',name,required)
        # Interface discovery only. This is not parity, payroll calculation, posting, or a migrated-history test.
