# -*- coding: utf-8 -*-
{
    'name': "permisos",

    'summary': """
        Solicitud y aprobacion de permisos, Calculo de vaciones""",

    'description': """
        Solicitud y aprobacion de permisos, Calculo de vaciones""",

    'author': "Romel Zavala / David Zuniga",
    'website': "https://www.megatk.net",
    "license": "LGPL-3",

    'category': 'Human Resources',
    'version': '20.0.1.0.0',

    'depends': ['base','hr', 'hr_holidays'],

    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'views/default_views.xml',
        'views/permisos_views.xml',
        'wizard/wizard_solicitar_permiso.xml',
        'views/print_permission.xml',
    ],
}
