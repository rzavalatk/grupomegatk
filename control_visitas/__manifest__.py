{
    'name': 'Control de Visitas',
    'version': '20.0.1.0.0',
    'description': 'Modulo para controlar visitas a las diferentes sucursales',
    'summary': 'Modulo para controlar visitas',
    'author': 'Alexander Reyes',
    'license': 'LGPL-3',
    'category': 'uncategorized',
    'depends': [
        'base',
        'mail',
        'web_legacy_shims',
        'campos_referencia',
        'formatos_papel_mega',
    ],
    'external_dependencies': {'python': ['xlsxwriter']},
    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'views/control_visita_mail.xml',
        'views/registros_visitas_view.xml',
        'views/reportes_visitas_view.xml',
        'views/visitas_record_view.xml',
        'views/visitas_view.xml',
        'views/main_menu.xml',
        'views/email_template.xml',
        'reports/reports.xml',   
        'reports/visitas_report.xml',   
    ],
    'assets': {
        'web.assets_backend': [
            'control_visitas/static/src/xml/visitas_menu_template.xml',
            'control_visitas/static/src/js/vistas_menu_action.js',
        ],
    },
    'auto_install': False,
    'application': True,
    'installable': True
}