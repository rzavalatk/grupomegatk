{
    'name': 'Website Theme Install',
    'description': "Propose to install a theme on website installation",
    'category': 'Website',
    'version': '16.0',
    "license": "LGPL-3",
    'data': [
        'views/assets.xml',
        'views/views.xml',
    ],
    'depends': ['website'],
    'qweb_template_dict': {
        'backend': [
            '/website_theme_install/static/src/less/website_theme_install.less',
        ],
    },
    # Legacy Odoo 16 theme installer; not part of the selected Odoo 20 lab suite.
    # Review migrated website/theme configuration separately before enabling.
    'auto_install': False,
}
