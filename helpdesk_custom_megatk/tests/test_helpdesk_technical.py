from lxml import html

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


    def test_studio_catalog_and_synthetic_template_render(self):
        """Diagnostic only: temporary manual fields, never a report release."""
        self.env.transaction.will_change_registry()
        model = self.env["ir.model"]._get("helpdesk.ticket")
        Field = self.env["ir.model.fields"]
        Ticket = self.env["helpdesk.ticket"]

        def manual(name, label, ttype, **kwargs):
            self.assertNotIn(name, Ticket._fields, "Requires a clean synthetic database")
            return Field.create({
                "model_id": model.id, "name": name, "field_description": label,
                "ttype": ttype, "store": True, "required": False,
                "readonly": False, "copied": True, **kwargs,
            })

        # Currency dependency is SYNTHETIC; its historical definition is unverified.
        manual("x_studio_currency_id", "Synthetic currency", "many2one", relation="res.currency")
        manual("x_studio_l", "L.", "monetary", currency_field="x_studio_currency_id")
        chars = {
            "x_studio_correo_electrnico": "Correo Electr\u00f3nico:",
            "x_studio_direccin_de_visita": "Direcci\u00f3n de visita:",
            "x_studio_la_persona_que_reporto": "La persona que reporto:",
            "x_studio_numero_de_serie": "Numero de Serie:",
            "x_studio_telfono": "Tel\u00e9fono:",
        }
        texts = {
            "x_studio_propsito_de_la_visita": "Prop\u00f3sito de la visita:",
            "x_studio_propsito_llamada": "Prop\u00f3sito Llamada:",
        }
        for name, label in chars.items():
            manual(name, label, "char")
        for name, label in texts.items():
            manual(name, label, "text")
        # Exact stored keys and labels from authorized 18.0 schema lookup;
        # test-only manual fields, not Python overrides or install data.
        catalog = {
            "x_studio_categoria": ("Categoria",
                "Impresora de Carnet|Reloj de Asistencia|Reloj de Control de Acceso|Monitor|Lector de barra|Impresora 3D|Anesteciador|Pieza de Mano|Motor de Implantes|Lector de Huella|Rayos X|Sensor|C\u00e1mara Intraoral}|Bomba de Succi\u00f3n|Impresora|Compresor|Ups|Usb|Pedal|CPU|Alta Velocidad|Autoclave|All-In-One|Micro Motor|Biometrico|Bomba de Agua|Lampara de Fotocurado|Bota Percha|Arenador|Base de Carga", 30),
            "x_studio_estado_del_equipo": ("Estado del Equipo:",
                "Sin Revisi\u00f3n|En Reparaci\u00f3n|Diagnostico|Pend. Aprobaci\u00f3n|RMA|Reparado|Equipo por Entregar|Entregado", 8),
            "x_studio_marca": ("Marca:",
                "HP|3NSTAR|ASUS|CANON|AHD HD|ALL-IN-ONE|CREALITY|ANVIZ|APX LOCATOR|DELL|BIO-ART|DENIMED|DIGITAL PERSONA|EQ-V|EVOLIS|ZEBRA|EIGTHTEEN|EPSON|FKG|FARGO|FONA|HID|JINME|HCT|RUNYES|RITTER|BUFFALO|REFINE|META BIOMED", 29),
            "x_studio_modelo": ("Modelo:",
                "C462H|1000S|101 - 00A|14 - CK0001A|18L|1902|2011B|23 L|4 EN 1|450|4500|4700 P|Colibri BR|7600|76X|8006|80K|PA-5|A1|A 350|A 380|EP 300|GC 100|GC 150|T5 PRO|VF- 30|Zenius|Zenius 2|Primacy|Primacy 2|ZXP Series 1|ZXP Series 3|ZXP Series 8|ZXP Series 9|ZXP Series 7|TC 550|ZC300|Ender 5|Ender 3|1:1 L|1:5 L|Ep-300 Series|XVS2530|DS 7+", 44),
            "x_studio_tipo_de_soporte": ("Tipo de Soporte:",
                "Llamada|Interno|Visita|Visita sin Costo|Taller|Sin Costo", 6),
            "x_studio_tipo_de_visita": ("Tipo de Visita:",
                "Cortesia|Contado|Garantia|Capacitacion|Instalacion", 5),
        }
        labels = {"C\u00e1mara Intraoral}": "C\u00e1mara Intraoral", "18L": "18 L"}
        for name, (label, values, count) in catalog.items():
            keys = values.split("|")
            self.assertEqual(len(set(keys)), count)
            expected = [(key, labels.get(key, key)) for key in keys]
            manual(name, label, "selection", selection_ids=[
                Command.create({"value": key, "name": desc, "sequence": i})
                for i, (key, desc) in enumerate(expected)
            ])
            self.assertEqual(tuple(Ticket._fields[name].selection), tuple(expected), name)

        # User default company A, active and document company B.
        self.a.street = "SYNTHETIC-A-FOOTER-UNIQUE"
        self.b.street = "SYNTHETIC-B-FOOTER-UNIQUE"
        partner = self.env["res.partner"].with_company(self.b).create({
            "name": "Synthetic customer B", "company_id": self.b.id,
            "lang": "en_US", "phone": "555-0100", "email": "synthetic@example.invalid",
        })
        ticket = self._ticket(self.foreign)
        ticket.write({
            "partner_id": partner.id, "x_studio_currency_id": self.b.currency_id.id,
            "x_studio_l": 123.45, "x_studio_telfono": "SYNTHETIC-PHONE",
            "x_studio_correo_electrnico": "diagnostic@example.invalid",
            "x_studio_la_persona_que_reporto": "SYNTHETIC-REPORTER",
            "x_studio_direccin_de_visita": "SYNTHETIC-VISIT-ADDRESS",
            "x_studio_numero_de_serie": "SYNTHETIC-SERIAL",
            "x_studio_propsito_de_la_visita": "SYNTHETIC-VISIT-PURPOSE",
            "x_studio_propsito_llamada": "SYNTHETIC-CALL-PURPOSE",
            "x_studio_categoria": "C\u00e1mara Intraoral}",
            "x_studio_modelo": "18L", "x_studio_marca": "ZEBRA",
            "x_studio_estado_del_equipo": "En Reparaci\u00f3n",
            "x_studio_tipo_de_soporte": "Visita", "x_studio_tipo_de_visita": "Garantia",
        })
        ticket.flush_recordset()
        ticket.invalidate_recordset()
        self.assertEqual(ticket.x_studio_categoria, "C\u00e1mara Intraoral}")
        self.assertEqual(ticket.x_studio_modelo, "18L")
        self.assertAlmostEqual(ticket.x_studio_l, 123.45, places=2)
        self.assertEqual(ticket.x_studio_currency_id, self.b.currency_id)
        own = ticket.with_user(self.manager).with_context(allowed_company_ids=[self.b.id, self.a.id])
        self.assertEqual(own.env.user.company_id, self.a)
        self.assertEqual(own.env.company, self.b)
        own.check_access("read")
        # Test-only internal QWeb rendering. Never enable real report actions.
        for key in ("orden_ingreso", "visita_tecnica", "entrega_equipo"):
            xmlid = "helpdesk_custom_megatk.helpdesk_ticket_" + key + "_template"
            with self.assertRaises(UserError):
                getattr(own, "action_print_" + key)()
            with self.assertRaises(UserError):
                own.env["report." + xmlid]._get_report_values(own.ids)
            rendered = own.env["ir.actions.report"]._render_template(xmlid, {
                "docs": own, "doc_ids": own.ids, "doc_model": "helpdesk.ticket",
            }).decode()
            # Assert rendered visible text without dumping embedded images on failure.
            rendered = html.fromstring(rendered).text_content()
            self.assertIn("SYNTHETIC-B-FOOTER-UNIQUE", rendered)
            self.assertNotIn("SYNTHETIC-A-FOOTER-UNIQUE", rendered)
            self.assertIn("SYNTHETIC-PHONE", rendered)
            if key == "visita_tecnica":
                self.assertIn("SYNTHETIC-VISIT-PURPOSE", rendered)
                self.assertIn("SYNTHETIC-VISIT-ADDRESS", rendered)
            else:
                self.assertIn("SYNTHETIC-SERIAL", rendered)
                self.assertIn("Accesorios pendientes de validar", rendered)
                self.assertNotIn("123.45", rendered)
