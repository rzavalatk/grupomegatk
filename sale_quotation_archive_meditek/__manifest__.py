{
    'name': 'MEDITEK: archivo reversible de cotizaciones',
    'version': '20.0.1.0.0',
    'license': 'LGPL-3',
    'description': 'Archivo reversible de cotizaciones de MEDITEK, con permisos y trazabilidad.',
    'depends': ['sale_management'],
    'data': ['security/groups.xml', 'views/sale_order.xml'],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
