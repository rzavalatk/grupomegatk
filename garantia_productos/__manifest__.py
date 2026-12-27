# -*- coding: utf-8 -*-
{
    'name': "Carta de Garantia",

    'summary': """
        Modulo para Agregar la Garantia al producto entregado en bodega
        """,

    'description': """
        Modulo para Agregar la Garantia al producto entregado en bodega
    """,

    'author': "Alejandro Zelaya",
    'website': "azelaya@megatk.com",
    'category': 'Usuarios',
    'version': '20.0.1.0.0',
    "license": "LGPL-3",

    'depends': ['base','stock','fields_megatk_stock','formatos_papel_mega'],

    'data': [
        'views/reports/letter_warrenty.xml',
        'views/stock_picking.xml',
        'views/company.xml',
    ],
}