import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { contains, defineModels, models, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { CashflowBankStatus } from "@megatk_cash_flow_forecast/components/bank_status/bank_status";

class CashflowPlan extends models.Model {
    _name = "cashflow.plan";
}
class BankSnapshot extends models.Model {
    _name = "cashflow.bank.reconciliation.snapshot";
}
defineMailModels();
defineModels([CashflowPlan, BankSnapshot]);

function dashboard(accounts = []) {
    return {
        company: "Synthetic company",
        currency: "HNL",
        totals: { real: 100, accounting: 90, difference: 10, absolute_difference: 10, match_percentage: 90 },
        accounts,
        history: [],
    };
}

test("bank dashboard renders distinct actual and book balances", async () => {
    onRpc("get_bank_status_dashboard_data", () => dashboard([{
        id: 1, name: "Synthetic account", journal: "Synthetic bank", currency: "HNL",
        real: 100, accounting: 90, real_original: 100, accounting_original: 90,
        difference_original: 10, match_percentage: 90, status: "review",
    }]));
    await mountWithCleanup(CashflowBankStatus);
    expect(".cashflow-kpi").toHaveCount(4);
    expect(".cashflow-kpi.text-success").toHaveText("90.0%");
    expect(".cashflow-status-review").toHaveCount(1);
    expect(".cashflow-account-name").toHaveText("Synthetic account");
});

test("capture refreshes the synthetic company dashboard", async () => {
    let loads = 0;
    let captures = 0;
    onRpc("get_bank_status_dashboard_data", () => { loads++; return dashboard(); });
    onRpc("action_capture_current_company", () => { captures++; return true; });
    await mountWithCleanup(CashflowBankStatus);
    expect(".alert-info").toHaveCount(1);
    await contains("button.btn-primary").click();
    await animationFrame();
    expect(captures).toBe(1);
    expect(loads).toBe(2);
});
