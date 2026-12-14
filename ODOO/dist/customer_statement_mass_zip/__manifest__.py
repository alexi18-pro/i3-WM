{
    "name": "Customer Statement Mass ZIP",
    "version": "19.0.1.0.0",
    "summary": "Generate one customer statement file per partner inside a ZIP",
    "category": "Accounting/Accounting",
    "author": "OpenAI",
    "license": "AGPL-3",
    "depends": ["partner_statement"],
    "data": [
        "security/ir.model.access.csv",
        "views/mass_statement_wizard_views.xml",
        "views/statement_logo_templates.xml",
    ],
    "installable": True,
    "application": False,
}
