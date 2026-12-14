from odoo import models, fields

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    fuel_vendor_price_id = fields.Many2one('fuel.vendor.price', string='Fuel Vendor Price', ondelete='set null', copy=False)
