from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged('post_install','-at_install')
class TestTechnicalHelpdesk20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.a=cls.env.company
        cls.b=cls.env['res.company'].create({'name':'Synthetic helpdesk B'})
        Team=cls.env['helpdesk.team']
        cls.team=Team.with_company(cls.a).create({'name':'Synthetic technical A','company_id':cls.a.id,'x_is_technical_area':True})
        cls.plain=Team.with_company(cls.a).create({'name':'Synthetic ordinary A','company_id':cls.a.id})
        cls.foreign=Team.with_company(cls.b).create({'name':'Synthetic technical B','company_id':cls.b.id,'x_is_technical_area':True})
        cls.manager=new_test_user(cls.env,login='synthetic_helpdesk_manager',
            groups='helpdesk.group_helpdesk_manager,base.group_multi_company',
            company_id=cls.a.id,company_ids=[Command.set([cls.a.id,cls.b.id])])

    def _ticket(self,team):
        return self.env['helpdesk.ticket'].with_company(team.company_id).create({
            'name':'Synthetic support ticket','team_id':team.id,
            'x_tecnico_diagnostico':'Synthetic diagnosis','x_tecnico_solucion':'Synthetic resolution'})

    def test_native_fields_and_team_flag(self):
        ticket=self._ticket(self.team)
        plain=self._ticket(self.plain)
        self.assertTrue(ticket.x_is_technical_area)
        self.assertFalse(plain.x_is_technical_area)
        self.assertEqual(ticket.x_tecnico_diagnostico,'Synthetic diagnosis')
        self.assertEqual(ticket.x_tecnico_solucion,'Synthetic resolution')
        self.assertEqual(ticket.company_id,self.a)

    def test_company_and_direct_print_guard(self):
        own=self._ticket(self.team).with_user(self.manager).with_context(allowed_company_ids=[self.a.id,self.b.id])
        own.check_access('read')
        foreign=self._ticket(self.foreign).with_user(self.manager).with_context(allowed_company_ids=[self.a.id,self.b.id])
        for method in ('action_print_orden_ingreso','action_print_visita_tecnica','action_print_entrega_equipo'):
            with self.assertRaises(UserError):
                getattr(own,method)()
            with self.assertRaises(AccessError):
                getattr(foreign,method)()
        for name in ('orden_ingreso','visita_tecnica','entrega_equipo'):
            report=own.env['report.helpdesk_custom_megatk.helpdesk_ticket_'+name+'_template']
            with self.assertRaises(UserError):
                report._get_report_values(own.ids)
            with self.assertRaises(AccessError):
                report._get_report_values(foreign.ids)
