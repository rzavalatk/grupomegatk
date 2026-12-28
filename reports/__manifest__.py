{
    'name': 'Control de reportes',
    'version': '20.0.1.0.0',
    'description': 'Modulo para control de reportes',
    'summary': 'Modulo para control de reportes e imprimirlos',
    'author': 'David Zuniga',
    'license': 'LGPL-3',
    'category': 'reports',
    'depends': [
        'base', 'stock', 'account', 'fields_megatk', 'crm'
    ],
    'data': [
        'security/groups.xml',
        'security/ir.model.access.csv',
        'security/ir.access.csv',
        'views/main_menu_view.xml',
        'views/stock_historial_view.xml',
        'views/customer_purchase_report.xml',
        'views/sistema_puntaje_spt_view.xml',
    ],
    'auto_install': False,
    'installable': True,
    'application': True,
    
}