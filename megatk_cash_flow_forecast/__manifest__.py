{
    "name": "Flujo de caja proyectado",
    "summary": "Proyección operativa de cobros, pagos y disponible por empresa",
    "version": "20.0.17.0.0",
    "category": "Accounting/Accounting",
    "author": "Grupo Megatk",
    "license": "LGPL-3",
    "depends": ["account", "account_reports", "mail"],
    "data": [
        "security/flujo_caja_security.xml",
        "security/ir.access.csv",
        "data/flujo_caja_cron.xml",
        "data/aged_partner_cashflow_report.xml",
        "views/flujo_caja_views.xml",
        "views/integracion_odoo_views.xml",
        "views/payment_completion_views.xml",
        "reports/portfolio_report.xml",
    ],
    "assets": {
        "web.assets_unit_tests": ["megatk_cash_flow_forecast/static/tests/bank_status.test.js"],
        "web.assets_backend": [
            "megatk_cash_flow_forecast/static/src/scss/cashflow_colors.scss",
            "megatk_cash_flow_forecast/static/src/components/aged_partner_cashflow/**/*",
            "megatk_cash_flow_forecast/static/src/components/bank_status/**/*",
        ],
    },
    "application": True,
    "installable": True,
}
