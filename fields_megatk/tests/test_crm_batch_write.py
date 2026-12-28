from datetime import timedelta
from odoo import Command, fields
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestCrmBatchFirstMovement20(TransactionCase):
    def test_first_movement_preserved_on_batch(self):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        company=self.env.company
        manager=new_test_user(self.env,login='qa_crm_batch_editor',groups='sales_team.group_sale_manager',
            company_id=company.id,company_ids=[Command.set(company.ids)])
        Lead=self.env['crm.lead'].with_context(tracking_disable=True,mail_create_nosubscribe=True)
        old=fields.Datetime.now()-timedelta(days=3)
        a=Lead.create({'name':'QA pending movement','company_id':company.id})
        b=Lead.create({'name':'QA old movement','company_id':company.id,'fecha_movimiento':old})
        (a|b).with_user(manager).write({'puntuado':True})
        self.assertTrue(a.fecha_movimiento)
        self.assertEqual(b.fecha_movimiento,old)
        self.assertTrue(a.puntuado and b.puntuado)
        first=a.fecha_movimiento
        (a|b).with_user(manager).write({'puntuado':False})
        self.assertEqual(a.fecha_movimiento,first)
        self.assertEqual(b.fecha_movimiento,old)
