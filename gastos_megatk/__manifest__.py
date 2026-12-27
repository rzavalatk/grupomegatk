# -*- encoding: utf-8 -*-
{
    "name": "Gestión de gastos Grupo Mega",
    "version": "20.0.1.0.0",
    "category": "accounting",
    "author": "David Zuniga - MegaTK",
    "license": "LGPL-3",
    "depends": [
        "base",
        "account",
        'banks',
        "analytic",
        "sale",
    ],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "wizard/wizard_generar_cheque.xml",
        "views/gastos_view.xml",
        "views/res_partner_view.xml",
        "views/conceptos_view.xml",
        "views/tarjeta_view.xml",
        #"views/sequence_view.xml",
        #"views/res_users_view.xml"
    ],
    "installable": True,
}
