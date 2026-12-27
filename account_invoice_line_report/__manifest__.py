# -*- coding: utf-8 -*-
{
    'name': 'Account Invoice Line Report',
    'summary': 'Lineas de facturas validadas ',
    'version': '20.0.1.0.0',
    'category': 'Account',
    "license": "LGPL-3",
    'author': 'David Zuniga',
    'depends': [
        'account', 'fields_megatk',
    ],
    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'security/crm_team_rule.xml',
        'report/account_invoice_report_view.xml',
    ],
    'installable': True,
}
