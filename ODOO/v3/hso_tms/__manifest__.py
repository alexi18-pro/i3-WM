{
    'name': 'HSO TMS Logistics',
    'version': '1.3', # Sube la versión para forzar actualización
    'category': 'Operations/TMS',
    'depends': [
        'base',
        'sale',
        'purchase',
        'stock',
        'fleet',
        'mail',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'views/sale_order_views.xml', # Carga primero las vistas de venta
        'views/purchase_order_views.xml',
        'views/tms_load_views.xml',
        'reports/tms_load_report.xml',
    ],
    'installable': True,
    'application': True,
}