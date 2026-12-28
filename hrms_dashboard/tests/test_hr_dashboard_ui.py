from odoo.tests import HttpCase, tagged
from odoo.addons.web.tests.test_js import unit_test_error_checker


@tagged("post_install", "-at_install")
class TestHRDashboardUI(HttpCase):
    def _run(self, preset):
        if not self.env.cr.dbname.startswith('grupomegatk-codex-odoo20-parallel-20261224-'):
            raise AssertionError('Requires isolated synthetic laboratory')
        name="@hrms_dashboard/summary"
        hash_value=0
        for char in name:
            hash_value=((hash_value << 5)-hash_value+ord(char)) & 0xFFFFFFFF
        self.browser_js(
            "/web/tests?headless&loglevel=2&preset=%s&timeout=15000&id=%08x" % (preset,hash_value),
            "", "", login="admin", timeout=240,
            success_signal="[HOOT] Test suite succeeded", error_checker=unit_test_error_checker,
        )

    def test_dashboard_desktop(self):
        self._run("desktop")

    def test_dashboard_mobile(self):
        self._run("mobile")
