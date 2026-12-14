
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class FuelTank(models.Model):
    _name = 'fuel.tank'
    _description = 'Fuel Tank'
    _inherit = ['mail.thread']
    _rec_name = 'name'

    name = fields.Char(string='Tank Name', required=True)
    station_id = fields.Many2one('fuel.station', string='Station', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Fuel Product', required=True,
        domain=[('is_storable', '=', True)])
    location_id = fields.Many2one('stock.location', string='Stock Location', required=True)
    capacity = fields.Float(string='Tank Capacity (Gal)', required=True)
    current_stock = fields.Float(string='Current Stock (Gal)', compute='_compute_current_stock', tracking=True)
    min_stock_alert = fields.Float(string='Min. Stock Alert (Gal)')
    state = fields.Selection([
        ('normal', 'Normal'),
        ('low', 'Low Stock'),
        ('critical', 'Critical'),
        ('empty', 'Empty'),
    ], string='Stock Status', compute='_compute_state')
    notes = fields.Text(string='Notes')
    delivery_ids = fields.One2many('fuel.delivery', 'tank_id', string='Deliveries')
    delivery_count = fields.Integer(compute='_compute_delivery_count', string='Deliveries')
    fill_percentage = fields.Float(string='Fill %', compute='_compute_fill_percentage')

    @api.depends('location_id', 'product_id', 'location_id.quant_ids.quantity')
    def _compute_current_stock(self):
        for rec in self:
            if rec.location_id and rec.product_id:
                quants = self.env['stock.quant'].search([
                    ('location_id', '=', rec.location_id.id),
                    ('product_id', '=', rec.product_id.id)
                ])
                rec.current_stock = sum(quants.mapped('quantity'))
            else:
                rec.current_stock = 0.0

    @api.depends('current_stock', 'capacity')
    def _compute_fill_percentage(self):
        for rec in self:
            if rec.capacity > 0:
                rec.fill_percentage = (rec.current_stock / rec.capacity) * 100.0
            else:
                rec.fill_percentage = 0.0

    @api.depends('delivery_ids')
    def _compute_delivery_count(self):
        for rec in self:
            rec.delivery_count = len(rec.delivery_ids)

    @api.depends('current_stock', 'min_stock_alert', 'capacity', 'fill_percentage')
    def _compute_state(self):
        for rec in self:
            if rec.current_stock <= 0:
                rec.state = 'empty'
            elif rec.min_stock_alert > 0:
                if rec.current_stock <= rec.min_stock_alert:
                    rec.state = 'critical'
                elif rec.current_stock <= rec.min_stock_alert * 1.5:
                    rec.state = 'low'
                else:
                    rec.state = 'normal'
            else:
                # Fallback to percentage-based states if min_stock_alert is not configured
                if rec.fill_percentage <= 10:
                    rec.state = 'critical'
                elif rec.fill_percentage <= 35:
                    rec.state = 'low'
                else:
                    rec.state = 'normal'

    @api.constrains('current_stock', 'capacity')
    def _check_stock_limits(self):
        for rec in self:
            if rec.current_stock < 0:
                raise ValidationError(_("Current stock cannot be less than 0 for tank '%s'.") % rec.name)
            if rec.current_stock > rec.capacity:
                raise ValidationError(_("Current stock (%s) cannot exceed the capacity (%s) for tank '%s'.") % (rec.current_stock, rec.capacity, rec.name))

    def action_stock_adjustment(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Stock Adjustment',
            'res_model': 'fuel.tank',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }

    def action_view_deliveries(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Fuel Deliveries',
            'res_model': 'fuel.delivery',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('tank_id', '=', self.id)],
            'context': {'default_tank_id': self.id, 'default_station_id': self.station_id.id},
        }

    def action_debug_stock(self):
        for rec in self:
            quants = self.env['stock.quant'].search([
                ('location_id', '=', rec.location_id.id),
                ('product_id', '=', rec.product_id.id)
            ])
            moves = self.env['stock.move'].search([
                ('location_id', '=', rec.location_id.id),
                ('product_id', '=', rec.product_id.id),
                ('state', '=', 'done')
            ])
            msg = "DEBUG INFO:\n"
            msg += "Tank: %s\n" % rec.name
            msg += "Location: %s\n" % rec.location_id.display_name
            msg += "Product: %s\n\n" % rec.product_id.display_name
            msg += "--- QUANTS ---\n"
            for q in quants:
                msg += "Quant ID: %s | Qty: %s | Reserved: %s\n" % (q.id, q.quantity, q.reserved_quantity)
            
            msg += "\n--- RECENT MOVES (OUT) ---\n"
            for m in moves[:5]:
                msg += "Move: %s | Qty: %s | Date: %s | State: %s\n" % (m.reference, m.quantity, m.date, m.state)
                
            raise ValidationError(msg)

