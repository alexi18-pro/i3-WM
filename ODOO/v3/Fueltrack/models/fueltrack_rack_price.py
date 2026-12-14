# -*- coding: utf-8 -*-
from odoo import models, fields

class FueltrackRackPrice(models.Model):
    _name = 'fueltrack.rack.price'
    _description = 'FuelTrack DTN Rack Price'
    _order = 'effective_date desc, terminal_code, product_code'

    terminal_code = fields.Char(string='Terminal Code', required=True, index=True)
    terminal_name = fields.Char(string='Terminal Name')
    state_code = fields.Char(string='State Code', index=True)
    padd_region = fields.Char(string='PADD Region', index=True)
    supplier = fields.Char(string='Supplier', index=True)
    product_code = fields.Char(string='Product Code', required=True, index=True)
    price_usd_gal = fields.Float(string='Price (USD/gal)', digits=(10, 4), required=True)
    effective_date = fields.Datetime(string='Effective Date', required=True, index=True)
    extracted_at = fields.Datetime(string='Extracted At')

    _sql_constraints = [
        ('unique_price_sync', 
         'unique(terminal_code, product_code, effective_date)', 
         'A price record already exists for this terminal, product, and effective date.')
    ]
