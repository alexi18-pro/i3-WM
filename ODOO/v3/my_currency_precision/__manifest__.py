# -*- coding: utf-8 -*-
{
    'name': 'Currency Decimal Override',
    'version': '1.0.0',
    'summary': 'Reduce decimal places of USD to 2 via SQL hook',
    'description': 'Post-init hook to adjust currency decimal places to 2',
    'author': 'Support Huron / HSO TECH',
    'license': 'LGPL-3',
    'category': 'Accounting',
    'depends': ['base', 'account'],
    # Cambiamos a post_init_hook porque Odoo pasa env, no cr
    'post_init_hook': 'alter_currency_precision',
    'installable': True,
    'application': False,
}
