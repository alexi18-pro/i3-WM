from odoo import models, fields

class AccountTax(models.Model):
    _inherit = 'account.tax'

    amount = fields.Float(
        string='Amount',
        digits=(16, 6),
        required=True,
    )
