# -*- coding: utf-8 -*-
{
    'name': "Grupos de accesos",

    'summary': """
        Modulo para manejar grupos de accesos que no puedan acceder a ciertas 
        funciones de odoo como cambiar responsable
        """,

    'description': """
        Modulo para manejar grupos de accesos
    """,

    'author': "Alejandro Zelaya",
    'contributors': [
        'David Zuniga - dalzubri.netlify.app',
    ],
    'website': "azelaya@megatk.com",
    "license": "LGPL-3",

    'category': 'Usuarios',
    'version': '20.0.1.0.0',

    'depends': ['base','base_setup','sale_stock','account','stock','crm'],

    'data': [
        'security/groups.xml',
        'security/stock_inventory_adjustments.xml',
        'security/edit_responsable.xml',
        'views/config.xml',
        'views/res_groups_view.xml',
        'views/res_users_view.xml',
        'views/crm_lead.xml',
    ],
}