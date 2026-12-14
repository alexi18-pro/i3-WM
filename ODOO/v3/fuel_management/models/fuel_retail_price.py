from odoo import models, fields, api



class FuelRetailPriceMirror(models.Model):
    _name = 'fuel.retail.price.mirror'
    _description = 'Retail Price Mirror from FuelTrack'

    name = fields.Char(string='Name', compute='_compute_name', store=True)
    fueltrack_price_id = fields.Many2one('fueltrack.price', string='FuelTrack Commodity', required=True)
    suggested_price = fields.Float(related='fueltrack_price_id.price', string='FuelTrack Price', readonly=True)
    
    product_id = fields.Many2one('product.product', string='My Product', required=True)
    current_product_price = fields.Float(related='product_id.list_price', string='Sale Price', readonly=False)
    current_product_cost = fields.Float(related='product_id.standard_price', string='Cost Price', readonly=False)
    
    sync_sale_price = fields.Boolean(string='Update Sale Price', default=False, help="Update the retail sale price when FuelTrack changes.")
    sync_cost_price = fields.Boolean(string='Update Cost Price', default=True, help="Update the product's internal cost when FuelTrack changes.")
    is_auto_sync = fields.Boolean(string='Auto Sync Enabled', default=True, help="If enabled, prices will update automatically in the background.")
    
    region_name = fields.Char(string='Region / Market', help="Visual placeholder for future FuelTrack regional integration.")
    
    last_sync_date = fields.Datetime(string='Last Sync Date', readonly=True)

    @api.depends('product_id', 'fueltrack_price_id')
    def _compute_name(self):
        for rec in self:
            if rec.product_id and rec.fueltrack_price_id:
                rec.name = f"{rec.product_id.name} <- {rec.fueltrack_price_id.name}"
            else:
                rec.name = "New Price Sync"

    def action_sync_now(self):
        for rec in self:
            if rec.suggested_price and rec.product_id:
                if rec.sync_sale_price:
                    rec.product_id.list_price = rec.suggested_price
                if rec.sync_cost_price:
                    rec.product_id.standard_price = rec.suggested_price
                rec.last_sync_date = fields.Datetime.now()

    @api.model
    def _cron_sync_prices(self):
        mirrors = self.search([('is_auto_sync', '=', True)])
        for rec in mirrors:
            if rec.suggested_price and rec.product_id:
                updated = False
                if rec.sync_sale_price and rec.product_id.list_price != rec.suggested_price:
                    rec.product_id.list_price = rec.suggested_price
                    updated = True
                if rec.sync_cost_price and rec.product_id.standard_price != rec.suggested_price:
                    rec.product_id.standard_price = rec.suggested_price
                    updated = True
                    
                if updated:
                    rec.last_sync_date = fields.Datetime.now()
