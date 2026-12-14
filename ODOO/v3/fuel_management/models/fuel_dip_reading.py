from odoo import models, fields, api

class FuelDipReading(models.Model):
    _name = 'fuel.dip.reading'
    _description = 'Tank Dip Reading'
    _rec_name = 'tank_id'

    shift_id = fields.Many2one('fuel.shift', string='Shift', required=True, ondelete='cascade')
    station_id = fields.Many2one('fuel.station', related='shift_id.station_id', store=True)
    tank_id = fields.Many2one('fuel.tank', string='Tank', required=True,
        domain="[('station_id', '=', station_id)]")
    product_id = fields.Many2one('product.product', related='tank_id.product_id', store=True, string='Product')

    opening_level = fields.Float(string='Opening Level (Gal)', digits=(16, 3))
    received_qty = fields.Float(string='Received During Shift (Gal)', digits=(16, 3))
    closing_level = fields.Float(string='Closing Level (Gal)', digits=(16, 3))
    expected_closing = fields.Float(string='Expected Closing (Gal)', compute='_compute_expected', store=True, digits=(16, 3))
    variance = fields.Float(string='Variance (Gal)', compute='_compute_variance', store=True, digits=(16, 3))
    notes = fields.Text(string='Notes')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Posted')
    ], string='Status', default='draft')

    @api.depends('opening_level', 'received_qty', 'shift_id', 'product_id')
    def _compute_expected(self):
        for rec in self:
            # Expected = opening + received - dispensed (from meter readings of same product/shift)
            dispensed = sum(
                self.env['fuel.meter.reading'].search([
                    ('shift_id', '=', rec.shift_id.id),
                    ('product_id', '=', rec.product_id.id),
                ]).mapped('dispensed_qty')
            )
            rec.expected_closing = rec.opening_level + rec.received_qty - dispensed

    @api.depends('expected_closing', 'closing_level')
    def _compute_variance(self):
        for rec in self:
            rec.variance = rec.closing_level - rec.expected_closing

    def action_post_variance(self):
        for rec in self:
            if rec.state == 'done':
                raise models.ValidationError("This reading is already posted.")
            if not rec.tank_id.location_id:
                raise models.ValidationError(f"Tank {rec.tank_id.name} does not have a stock location configured.")
                
            if rec.closing_level < 0:
                raise models.ValidationError("Closing level cannot be negative.")
                
            # Get current stock to calculate difference
            quants = self.env['stock.quant'].search([
                ('product_id', '=', rec.product_id.id),
                ('location_id', '=', rec.tank_id.location_id.id)
            ])
            current_qty = sum(quants.mapped('quantity'))
            variance_qty = rec.closing_level - current_qty
            
            if variance_qty != 0:
                # Use Odoo's robust API for adding/removing stock (version-agnostic)
                self.env['stock.quant']._update_available_quantity(
                    rec.product_id,
                    rec.tank_id.location_id,
                    variance_qty
                )
            
            rec.state = 'done'
