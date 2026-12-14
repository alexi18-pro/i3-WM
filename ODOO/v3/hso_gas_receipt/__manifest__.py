{
    'name': 'HSO Gas Receipt Management',
    'version': '18.0.1.0.3',
    'summary': 'Process and print gas station receipts',
    'description': """
        Module to process gas station receipts with custom layout and report.
        Based on Huron Smith Oil Co. format.
    """,
    'author': 'HSO Technology',
    'website': 'https://hsotechnology.com/',
    'category': 'Sales',
    'depends': ['base', 'mail', 'product', 'account'],
    'data': [
        'security/security_groups.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'views/gas_receipt_views.xml',
        'reports/gas_receipt_report.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
