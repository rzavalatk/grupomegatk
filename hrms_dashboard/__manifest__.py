# -*- coding: utf-8 -*-
{
    'name': "Open HRMS - Dashboard de RRHH",
    'version': '20.0.1.0.0',
    'summary': """Open HRMS - Panel de Control de Recursos Humanos""",
    'description': """Panel de control interactivo para Open HRMS con gráficos 
    y estadísticas de empleados, asistencias, ausencias y nóminas""",
    'category': 'Generic Modules/Human Resources',
    'live_test_url': 'https://youtu.be/XwGGvZbv6sc',
    'author': 'Cybrosys Techno solutions,Open HRMS',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.openhrms.com",
    'depends': ['hr', 'hr_holidays', 'hr_attendance', 'web'],
    'data': [
        'security/ir.access.csv',
        'report/broadfactor.xml',
        'views/hrms_dashboard_menus.xml',
    ],
    'assets': {
        'web.assets_unit_tests': ['hrms_dashboard/static/tests/summary.test.js'],
        'web.assets_backend': [
            'hrms_dashboard/static/src/js/dashboard.js',
            'hrms_dashboard/static/src/xml/dashboard.xml',
        ],
    },
    'images': ["static/description/banner.jpg"],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
}
