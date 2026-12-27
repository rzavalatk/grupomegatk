# -*- coding: utf-8 -*-
{
    'name': "Restringir Vendedor",

    'summary': """
        Restringe accesos menores al vendedor en el sistema
        """,

    'description': """
        Restringe accesos menores al vendedor en el sistema

    """,
    'author': "Alejandro Zelaya / David Zuniga",
    'website': "azelaya@megatk.com",
    'category': 'Usuarios',
    "license": "LGPL-3",
    'version': '20.0.1.0.0',
    'depends': ['base','crm','sale'],
    'data': [
        # 'security/security.xml',
        'views/res_users.xml',
    ],
}