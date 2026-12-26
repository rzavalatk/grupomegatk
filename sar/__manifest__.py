# -*- coding: utf-8 -*-

{
    'name': "Facturación Electrónica Honduras",
    'summary': """
        Regulación del SAR para regimene de facturación para autoimpresores
        """,
    'description': """
         Regulación del SAR para regimene de facturación para autoimpresores
    """,
    'author': 'David Zuniga.',
    'version': '20.0.1.0.0',
    'license': 'Other proprietary',
    'maintainer': '',
    'contributors': '',
    'category': 'Extra Tools',
    'depends': ['base', 'account', 'point_of_sale'],
    'data': [
        "security/groups.xml",
        "security/ir.access.csv",
        "wizard/journal_settings_view.xml",
        "views/config_journal_view.xml",
        "views/config_authorization_code_view.xml",
        "views/ir_sequence_view.xml",
        "views/account_invoice_view.xml",
    ],
    'demo': [
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
