{
    'name': 'ecogreen',
    'version': '1.0.0',
    'category': 'Tools',
    'summary': 'Connects Odoo with the EcoGreen API to import prices and metadata',
    'description': """
Module developed by HSO Technology (https://www.hsotechnology.com).

This module allows you to:
 - Configure the connection to the EcoGreen API.
 - Import product metadata (code_id, description, units, delivery mode).
 - Import historical and updated prices from EcoGreen with all available fields.
 - Enrich price records with human-readable descriptions and units.
""",
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/api_config_view.xml',
        'views/api_config_menu.xml',
        # 'views/api_config_model.xml',  <-- REMOVIDO para evitar duplicar ir.model
        'views/ecogreen_tank_views.xml',
        'data/ir_cron.xml',
    ],
    'icon': 'static/description/icon.png',
    'images': ['static/description/icon.png'],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
