import { expect, test } from "@odoo/hoot";
import { defineModels, models, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { HrDashboard } from "@hrms_dashboard/js/dashboard";

class Employee extends models.Model {
    _name = "hr.employee";
}
defineModels([Employee]);
defineMailModels();

test("HR summary differentiates zero and no access", async () => {
    onRpc("megatk_hr_dashboard_summary", () => ({
        company: "Synthetic HR company",
        as_of: "2026-12-28",
        employee_count: 7,
        pending_leave_count: 0,
        approved_leave_today_count: null,
    }));
    await mountWithCleanup(HrDashboard);
    expect(".o_action > h2").toHaveText("Resumen de Recursos Humanos");
    expect(".o_action > p").toHaveCount(2);
    expect(".card").toHaveCount(3);
    expect(".card h2").toHaveCount(3);
    expect(".row > div:nth-child(1) .card h2").toHaveText("7");
    expect(".row > div:nth-child(2) .card h2").toHaveText("0");
    expect(".row > div:nth-child(3) .card h2").toHaveText("Sin acceso");
});
