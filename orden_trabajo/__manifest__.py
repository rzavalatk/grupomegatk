# -*- coding: utf-8 -*-
{
    "name": "Orden de trabajo sale order",
    "author": "Romel Zavala / David Zuniga odoo 12 - 18 migration",
    "description": "Orden de Trabajo",
    "category": "Uncategorized",
    "license": "LGPL-3",
    "version": "20.0.1.0.0",
    "depends": ["base",
        "base_import",
        "sale",
        "account",
        "fields_megatk",
      ],
    # always loaded
    'data': [
        'security/groups.xml',
        'views/sale_order_views.xml',
        'reports/external_layout_standard_ot.xml',
        'reports/external_layout_ot.xml',
        'reports/ot_sale_order.xml',
        'reports/orden_trabajo_print_view.xml',
        ],
    "auto_install": False,
    "installable": True,
}