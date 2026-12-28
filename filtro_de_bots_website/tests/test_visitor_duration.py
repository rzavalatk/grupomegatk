from datetime import timedelta
from uuid import uuid4
from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVisitorDuration20(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        cls.Visitor = cls.env['website.visitor']
        cls.Config = cls.env['ir.config_parameter']
        cls.Config.set_param('website.visitors.live.duration', '3')
        cls.now = fields.Datetime.now()

    def _visitor(self, seconds):
        rec = self.Visitor.create({'access_token': uuid4().hex,
            'website_id': self.env['website'].search([], limit=1).id,
            'last_connection_datetime': self.now + timedelta(seconds=seconds)})
        self.cr.execute('UPDATE website_visitor SET create_date=%s WHERE id=%s',
                        (self.now, rec.id))
        rec.invalidate_recordset(['create_date', 'duration', 'set_duration'])
        return rec

    def test_duration_and_filter(self):
        short, boundary, long, reversed_time = [self._visitor(n) for n in (1, 3, 90001, -5)]
        self.assertEqual(long.duration, 90001)
        self.assertEqual(reversed_time.duration, 0)
        self.assertFalse(boundary.set_duration)
        subset = [('id', 'in', (short|boundary|long|reversed_time).ids)]
        self.assertEqual(self.Visitor.search(subset + [('set_duration', '=', True)]), long)
        self.assertEqual(set(self.Visitor.search(subset + [('set_duration', '=', False)]).ids),
                         set((short|boundary|reversed_time).ids))
        long.last_connection_datetime = self.now
        self.assertEqual(long.duration, 0)
        self.assertFalse(self.Visitor.search(subset + [('set_duration', '=', True)]))

    def test_no_deletion_or_polling_and_invalid_threshold(self):
        v = self._visitor(1)
        self.Config.set_param('website.visitors.live.duration', 'invalid')
        self.assertFalse(v.set_duration)
        self.Visitor.calculate_duration()
        self.Visitor._cron_remove_bots()
        self.assertTrue(v.exists())
        self.assertFalse(self.env.ref('filtro_de_bots_website.ir_cron_add_duration').active)
        self.assertFalse(self.env.ref('filtro_de_bots_website.ir_cron_archive_bot_visitors').active)
