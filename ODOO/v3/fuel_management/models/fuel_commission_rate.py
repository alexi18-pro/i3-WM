from odoo import models, fields, api

class FuelCommissionRate(models.Model):
    _name = 'fuel.commission.rate'
    _description = 'Fuel Commission Rate'
    _rec_name = 'rate_key'

    station_id = fields.Many2one('fuel.station', string='Store ID (Station)', required=True)
    product_id = fields.Many2one('product.product', string='Product', required=True)
    commission_rate = fields.Float(string='Commission Rate', required=True, digits=(16, 4))
    commission_type = fields.Selection([
        ('gross_margin', 'Gross Margin %'),
        ('cents_gal', 'Cents/Gallon'),
    ], string='Commission Type', required=True, default='gross_margin')
    rate_key = fields.Char(string='Rate Key', compute='_compute_rate_key', store=True)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('station_product_uniq', 'unique(station_id, product_id)', 'A commission rate for this Store and Product already exists.')
    ]

    @api.depends('station_id', 'product_id')
    def _compute_rate_key(self):
        for record in self:
            if record.station_id and record.product_id:
                record.rate_key = f"{record.station_id.name}|{record.product_id.name}"
            else:
                record.rate_key = "New Rate"
