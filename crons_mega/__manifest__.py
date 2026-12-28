# -*- coding: utf-8 -*-
{
    'name': "Modulo con acciones automatizadas",
    'summary': """
        Maneja la mayoria de acciones automatizadas de Megatk
        """,
    'description': """
        Maneja la mayoria de acciones automatizadas de Megatk
    """,
    'author': "David Zuniga - MegaTK",
    'website': "dzuniga@megatk.com",
    'category': 'Accounting',
    'version': '20.0.1.0.0',
    "license": "LGPL-3",
    'depends': ['base', 'base_setup','account','fields_megatk','stock','hr'],
    'data': [
        'security/ir.access.csv',
        'wizard/wizard.xml',
        'data/due_invoice_action.xml',
        'data/date_due_invoice_action.xml',
        'data/email_template_invo_due.xml',
        'data/email_template_invoices_date_due.xml',
        #'views/account_invoice.xml',
        'views/cierre_diario_cron.xml',
        #'views/invoice_expire_cron.xml',
        #'views/product_expired_cron.xml',
        'views/report_marca_cron.xml',
        'views/cierre.xml',
        'views/order_point.xml',
        #'views/invoice_expire.xml',
        'views/cierre_config.xml',
        'views/cierre_cxc.xml',
        'views/product_report.xml',
        'views/cierre_line.xml',
        'views/preview.xml',
        'views/email_template.xml',
        'views/email_template_2.xml',
        # native stock lot view retained without overriding company
        # legacy settings not loaded; original config records retained
    ]
}
