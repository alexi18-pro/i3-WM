from odoo import models, fields, api

class FuelVendorPrice(models.Model):
    _name = 'fuel.vendor.price'
    _description = 'Fuel Vendor Price'
    _order = 'date desc, station_id, vendor_id'

    name = fields.Char(string='Cost Key', compute='_compute_name', store=True)
    station_id = fields.Many2one('fuel.station', string='Store ID (Station)')
    vendor_id = fields.Many2one('res.partner', string='Vendor')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    date = fields.Date(string='Period', required=True, default=fields.Date.context_today)
    invoice_line_ids = fields.One2many('account.move.line', 'fuel_vendor_price_id', string='Invoice Lines', readonly=True)
    invoice_count = fields.Integer(string='Invoice Count', compute='_compute_invoice_count')
    
    # Financial fields mapping to Excel
    purchased_gallons = fields.Float(string='Total Purchased Gallons', digits='Volume')
    total_product_cost = fields.Float(string='Total Product Cost $')
    total_freight = fields.Float(string='Total Freight $')
    
    # Computed fields mapping to Excel
    total_landed = fields.Float(string='Total Landed $', compute='_compute_financials', store=True)
    weighted_cost = fields.Float(string='Weighted Cost $/Gal', compute='_compute_financials', store=True, digits=(16, 5))
    
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id, string='Currency')
    
    # Keep standard price field for backward compatibility, mapped to weighted_cost
    price = fields.Float(string='Unit Price', related='weighted_cost', readonly=True)

    _sql_constraints = [
        ('vendor_product_station_date_uniq', 'unique(vendor_id, product_id, station_id, date)', 'A price for this configuration already exists on this date.')
    ]

    @api.depends('station_id', 'vendor_id', 'product_id', 'date')
    def _compute_name(self):
        for record in self:
            if record.product_id and record.date:
                # To match Excel "James|87 E-10|46174" format dynamically
                station_str = record.station_id.name if record.station_id else (record.vendor_id.name if record.vendor_id else "Unknown")
                product_str = record.product_id.name
                # We use Odoo's ISO string for date instead of serial number for better readability
                date_str = str(record.date) 
                record.name = f"{station_str}|{product_str}|{date_str}"
            else:
                record.name = 'New Price Record'



    @api.depends('purchased_gallons', 'total_product_cost', 'total_freight')
    def _compute_financials(self):
        for record in self:
            record.total_landed = record.total_product_cost + record.total_freight
            if record.purchased_gallons:
                record.weighted_cost = record.total_landed / record.purchased_gallons
            else:
                record.weighted_cost = 0.0

    def _compute_invoice_count(self):
        for record in self:
            record.invoice_count = len(record.invoice_line_ids.mapped('move_id'))
            
    def action_view_invoices(self):
        self.ensure_one()
        invoices = self.invoice_line_ids.mapped('move_id')
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_in_invoice_type")
        if len(invoices) > 1:
            action['domain'] = [('id', 'in', invoices.ids)]
        elif len(invoices) == 1:
            form_view = [(self.env.ref('account.view_move_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = invoices.id
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action
