{
    'name': 'FuelTrack',
    'version': '18.0.2.1.0',
    'category': 'Tools',
    'summary': 'Connects Odoo with FuelTrack Pro API to import commodity prices and market intelligence',
    'description': """
Module developed by HSO Technology (https://www.hsotechnology.com).
This module allows you to:
 - Configure the connection to the FuelTrack Pro API.
 - Import commodity prices (Crude, Distillates, Gasoline, Gas) in real-time.
 - Import market intelligence reports (EIA).
 - Automatic sync via CRON and manual sync via button.
 - Track sync history with detailed logs.
""",
    'author': 'HSO Technology',
    'website': 'https://www.hsotechnology.com',
    'depends': ['base', 'mail'],
    'data': [
        # 1. SECURITY
        'security/ir.model.access.csv',

        # 2. DATA / CRON
        'data/ir_cron.xml',

        # 3. VIEWS
        'views/fueltrack_config_view.xml',
        'views/fueltrack_price_views.xml',
        'views/fueltrack_price_history_views.xml',
        'views/fueltrack_news_views.xml',
        'views/fueltrack_sync_log_views.xml',
        'views/fueltrack_config_menu.xml',
        'views/fueltrack_rack_price_views.xml',

        # 4. WIZARDS
        'wizards/fueltrack_sync_wizard_view.xml',
    ],
    'icon': 'static/description/icon.png',
    'images': [
        'static/description/icon.png',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
