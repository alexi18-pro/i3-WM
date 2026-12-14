# -*- coding: utf-8 -*-
{
    "name": "HSO - Aged Partner Balance PDF Logo",
    "version": "18.0.1.3.0",
    "category": "Accounting/Reports",
    "summary": "Adds company logo to Aged Payable, Aged Receivable and Customer Statement PDF exports without modifying account_reports.",
    "author": "HSO TECH",
    "license": "LGPL-3",
    "depends": ["account_reports"],
    "data": [
        "data/aged_payable_pdf_export_templates.xml",
        "views/company_information_inherit.xml",
    ],
    "installable": True,
    "application": False,
}
