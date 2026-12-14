from odoo import models, fields, api

class FuelNozzle(models.Model):
    _name = 'fuel.nozzle'
    _description = 'Fuel Nozzle'
    _rec_name = 'name'

    name = fields.Char(string='Nozzle Name', required=True)
    pump_id = fields.Many2one('fuel.pump', string='Pump', required=True, ondelete='cascade')
    station_id = fields.Many2one('fuel.station', string='Station', related='pump_id.station_id', store=True)
    tank_id = fields.Many2one('fuel.tank', string='Source Tank', required=True,
        domain="[('station_id', '=', station_id)]")
    product_id = fields.Many2one('product.product', string='Fuel Product', related='tank_id.product_id', store=True)
    current_price = fields.Float(string='Current Price', digits='Product Price')
    state = fields.Selection([
        ('active', 'Active'),
        ('maintenance', 'Under Maintenance'),
        ('inactive', 'Inactive'),
    ], string='Status', default='active')
    notes = fields.Text(string='Notes')
