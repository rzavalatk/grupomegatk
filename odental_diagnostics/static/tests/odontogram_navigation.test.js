import { expect, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { contains, defineModels, fields, models, mountView } from "@web/../tests/web_test_helpers";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import "@odental_diagnostics/js/odontogram_chart";

class Chart extends models.Model {
    _name = "odental.odontogram";
    name = fields.Char();
    state = fields.Selection({ selection: [["draft", "Draft"], ["signed", "Signed"]] });
    dentition = fields.Selection({ selection: [["permanent", "Permanent"]] });
    numbering_system = fields.Selection({ selection: [["fdi", "FDI"], ["ada", "ADA"]] });
    _records = [
        { id: 1, name: "Synthetic chart A", state: "draft", dentition: "permanent", numbering_system: "fdi" },
        { id: 2, name: "Synthetic chart B", state: "signed", dentition: "permanent", numbering_system: "ada" },
    ];
}
class Tooth extends models.Model {
    _name = "odental.tooth";
    code = fields.Char();
    ada_code = fields.Char();
    name = fields.Char();
    dentition = fields.Char();
    tooth_type = fields.Char();
    _records = [{ id: 11, code: "11", ada_code: "8", name: "Synthetic incisor", dentition: "permanent", tooth_type: "incisor" }];
}
class Finding extends models.Model {
    _name = "odental.odontogram.finding";
    odontogram_id = fields.Many2one({ relation: "odental.odontogram" });
    tooth_id = fields.Many2one({ relation: "odental.tooth" });
    surface = fields.Char();
    condition = fields.Char();
    status = fields.Char();
    notes = fields.Char();
    _records = [
        { id: 1, odontogram_id: 1, tooth_id: 11, surface: "whole", condition: "caries", status: "existing" },
        { id: 2, odontogram_id: 2, tooth_id: 11, surface: "whole", condition: "restoration", status: "existing" },
    ];
}
defineMailModels();
defineModels([Chart, Tooth, Finding]);

const arch = `<form><sheet><field name="state" invisible="1"/><field name="dentition" invisible="1"/>
    <field name="numbering_system" invisible="1"/><field name="name" widget="odental_tooth_chart" readonly="1"/>
    </sheet></form>`;
const mount = (resId) => mountView({ type: "form", resModel: "odental.odontogram", resIds: [1, 2], resId, arch });

test("chart navigation switches findings and numbering without showing another record", async () => {
    await mount(1);
    expect(".odt-tooth__code").toHaveText("11");
    expect("button.odt-zone--alert").toHaveCount(1);
    expect("button.odt-zone--existing").toHaveCount(0);
    await contains(".o_pager_next").click();
    await animationFrame();
    expect(".odt-tooth__code").toHaveText("8");
    expect("button.odt-zone--alert").toHaveCount(0);
    expect("button.odt-zone--existing").toHaveCount(1);
    expect("button.odt-tooth__whole").toHaveAttribute("disabled");
});

test("signed chart loads read-only findings without prior record context", async () => {
    await mount(2);
    expect(".odt-tooth__code").toHaveText("8");
    expect("button.odt-zone--alert").toHaveCount(0);
    expect("button.odt-zone--existing").toHaveCount(1);
    expect("button.odt-tooth__whole").toHaveAttribute("disabled");
});
