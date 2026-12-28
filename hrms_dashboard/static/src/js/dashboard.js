/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
export class HrDashboard extends Component {
    static template = "hrms_dashboard.Summary";
    static props = ["*"];
    setup() {
        this.orm = useService("orm");
        this.state = useState({summary: null});
        onWillStart(async () => {
            this.state.summary = await this.orm.call("hr.employee", "megatk_hr_dashboard_summary", []);
        });
    }
}
registry.category("actions").add("hr_dashboard", HrDashboard);
