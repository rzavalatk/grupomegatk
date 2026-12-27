# -*- coding: utf-8 -*-
{
    'name': "Conciliación bancaria",
    'summary': """
        Módulo de Conciliación bancaria 
        """,
    'description': """
        Bancos y conciliación
    """,
    'author': "David Zuniga - MegaTK",
    'category': 'Banking',
    'version': '20.0.1.0.0',
    "license": "LGPL-3",
    'depends': ['base', 'account', 'banks','formatos_papel_mega','analytic'],
    'data': [
        "security/groups.xml",
        "security/ir.access.csv",
        "wizard/wizard_generar_movimiento.xml",
        "views/conciliacion_view.xml", 
        "reports/conciliacion_print.xml",
        "reports/conciliacion_print_view.xml",
        "reports/no_conciliacion_print.xml",
        "reports/unconciliacion_print_view.xml",
    ],
    'demo': [
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
