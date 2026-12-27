# -*- coding: utf-8 -*-
{
    'name': "Comisiones",

    'summary': """
        Modulo para calcular las comisiones de los usuarios del sistema
        """,

    'description': """
        Modulo para calcular las comisiones de los usuarios del sistema
    """,

    'author': "Alejandro Zelaya / David Zuniga",
    'website': "azelaya@megatk.com",
    'category': 'Usuarios',
    'version': '20.0.1.0.0',

    'depends': ['base','account','hr','fields_megatk','precios_megatk','campos_referencia'],

    'data': [
        'security/ir.access.csv',
        'views/account_comisiones_line.xml',
        'views/account_comisiones.xml',
        # 'views/journal.xml',
    ],
    'external_dependencies': {'python': ['xlsxwriter']},
}
