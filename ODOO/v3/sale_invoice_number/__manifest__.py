# -*- coding: utf-8 -*-
{
    'name': 'Sale Invoice Number on PDF',
    'version': '1.0',
    'category': 'Sales',
    'summary': 'Shows the Invoice Number from the sale order on the invoice PDF',
    'description': """
        Extends the Sale and Account modules to display the custom
        'Invoice Number' field (x_studio_invoice_number) from a sale order
        on the generated invoice PDF report.

        If the field is not set on the originating sale order, nothing
        is printed on the invoice. No original modules are modified.
    """,
    'depends': ['sale', 'account'],
    'data': [
        'report/report_invoice_inherit.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
