# -*- coding: utf-8 -*-
{
    'name': 'Website Get Quote Shop for Product Variant',
    'version': '18.0.0.0',
    'category': 'eCommerce',
    'summary': 'Get Quote for product variants on website (creates SO + CRM Opportunity linked)',
    'description': """
This app lets visitors request a quote for product variants. It creates Sale Orders and CRM Opportunities,
and links them together. Works for guest or logged-in users.
    """,
    'author': 'BROWSEINFO',
    'website': 'https://www.browseinfo.com',
    'price': 35,
    'currency': 'EUR',
    'license': 'OPL-1',   # <-- deja solo UNA clave license
    'depends': ['website', 'website_sale', 'sale_management', 'crm', 'sale_crm'],
    'data': [
        'security/ir.model.access.csv',
        'data/data.xml',
        'views/product_view.xml',
        'views/website_quote_templates.xml',
        'views/templates.xml',
    ],
    'qweb': [],
    'auto_install': False,
    'installable': True,
    'images': ["static/description/Banner.gif"],
    'assets': {
        'web.assets_frontend': [
            'odoo_website_product_variant_quote/static/src/js/web.js',
            'odoo_website_product_variant_quote/static/src/js/quote_enable.js',
        ],
        # Muy importante: también incluir en el bundle minimal
        'web.assets_frontend_minimal': [
            'odoo_website_product_variant_quote/static/src/js/quote_enable.js',
        ],
    },
}
