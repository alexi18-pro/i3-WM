from odoo import models, fields, api, _
from odoo.exceptions import UserError

class FuelDelivery(models.Model):
    _name = 'fuel.delivery'
    _description = 'Fuel Delivery & Purchase Cost History'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _order = 'date desc, id desc'

    name = fields.Char(string='Delivery Reference', required=True, copy=False, default='New', tracking=True)
    station_id = fields.Many2one('fuel.station', string='Station', required=True, tracking=True)
    tank_id = fields.Many2one('fuel.tank', string='Target Tank', required=True,
        domain="[('station_id', '=', station_id)]", tracking=True)
    product_id = fields.Many2one('product.product', related='tank_id.product_id', store=True, string='Fuel Product')
    
    date = fields.Datetime(string='Delivery Date', required=True, default=fields.Datetime.now, tracking=True)
    vendor_id = fields.Many2one('res.partner', string='Supplier / Vendor', required=True, tracking=True)
    delivery_note = fields.Char(string='Delivery Note / Invoice Ref', required=True, tracking=True)
    
    qty_received = fields.Float(string='Received Volume (Gal)', required=True, digits=(16, 3), tracking=True)
    unit_cost = fields.Float(string='Purchase Cost per Liter', required=True, digits='Product Price', tracking=True)
    total_cost = fields.Float(string='Total Cost', compute='_compute_total_cost', store=True, digits='Account')
    picking_id = fields.Many2one('stock.picking', string='Inventory Receipt', readonly=True, copy=False)
    invoice_id = fields.Many2one('account.move', string='Vendor Bill', readonly=True, copy=False)    
    shift_id = fields.Many2one('fuel.shift', string='Shift',
        domain="[('station_id', '=', station_id)]",
        help='Optional: Link this delivery to a specific shift.')
    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)
    
    currency_id = fields.Many2one('res.currency', related='station_id.company_id.currency_id')
    notes = fields.Text(string='Notes')

    @api.depends('qty_received', 'unit_cost')
    def _compute_total_cost(self):
        for rec in self:
            rec.total_cost = rec.qty_received * rec.unit_cost

    @api.onchange('product_id')
    def _onchange_product_id_cost(self):
        for rec in self:
            if rec.product_id:
                mirror = self.env['fuel.retail.price.mirror'].search([('product_id', '=', rec.product_id.id)], limit=1)
                if mirror and mirror.suggested_price:
                    rec.unit_cost = mirror.suggested_price
                else:
                    rec.unit_cost = rec.product_id.standard_price

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('fuel.delivery') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft deliveries can be confirmed.'))
            if rec.qty_received <= 0:
                raise UserError(_('Received volume must be greater than zero.'))
            if rec.unit_cost <= 0:
                raise UserError(_('Unit purchase cost must be greater than zero.'))
            if not rec.tank_id.location_id:
                raise UserError(_('The selected tank does not have a linked Stock Location. Please configure it.'))
            
            projected_stock = rec.tank_id.current_stock + rec.qty_received
            if projected_stock > rec.tank_id.capacity:
                raise UserError(_(
                    "Cannot confirm delivery! The tank '%s' has a capacity of %s L. "
                    "Current stock is %s L. Receiving %s L would exceed the capacity by %s L."
                ) % (
                    rec.tank_id.name, 
                    rec.tank_id.capacity, 
                    rec.tank_id.current_stock, 
                    rec.qty_received, 
                    projected_stock - rec.tank_id.capacity
                ))
            
            # --- Native Odoo Stock Move Logic ---
            picking_type = self.env.ref('stock.picking_type_in')
            supplier_location = self.env.ref('stock.stock_location_suppliers')
            dest_location = rec.tank_id.location_id

            picking = self.env['stock.picking'].sudo().create({
                'partner_id': rec.vendor_id.id,
                'picking_type_id': picking_type.id,
                'location_id': supplier_location.id,
                'location_dest_id': dest_location.id,
                'origin': rec.name,
            })

            move = self.env['stock.move'].sudo().create({
                'product_id': rec.product_id.id,
                'product_uom_qty': rec.qty_received,
                'product_uom': rec.product_id.uom_id.id,
                'picking_id': picking.id,
                'location_id': supplier_location.id,
                'location_dest_id': dest_location.id,
            })

            # Confirm and validate the picking to move the stock instantly
            picking.action_confirm()
            picking.action_assign()
            
            # Write done quantity directly to the move (Odoo 17/18 propagates this to the move_line)
            for move in picking.move_ids:
                move.quantity = rec.qty_received
                if hasattr(move, 'picked'):
                    move.picked = True
                    
                    
            try:
                with self.env.cr.savepoint():
                    picking.button_validate()
            except Exception as e:
                # If validation is blocked (e.g. by Quality Checks), we leave the picking in 'assigned' state.
                error_msg = str(e)
                if hasattr(e, 'args') and e.args:
                    error_msg = e.args[0]
                rec.message_post(body=_(
                    "⚠️ <b>Inventory Receipt Pending Manual Validation</b><br/>"
                    "The inventory receipt <b>%s</b> was created but could not be auto-validated, likely due to a required Quality Inspection.<br/>"
                    "<b>Reason:</b> %s<br/><br/>"
                    "<i>Please go to the Inventory module, complete the required checks, and validate the receipt manually to increase the tank stock.</i>"
                ) % (picking.name, error_msg))

            rec.picking_id = picking.id
            
            # Update product standard price (cost) in Odoo product master
            if rec.product_id:
                rec.product_id.sudo().write({'standard_price': rec.unit_cost})
                
            # --- Auto-Record Vendor Price ---
            price_record = False
            if rec.vendor_id and rec.product_id and rec.unit_cost:
                price_record = self.env['fuel.vendor.price'].search([
                    ('vendor_id', '=', rec.vendor_id.id),
                    ('product_id', '=', rec.product_id.id),
                    ('station_id', '=', rec.station_id.id),
                    ('date', '=', rec.date.date())
                ], limit=1)
                if not price_record:
                    price_record = self.env['fuel.vendor.price'].create({
                        'vendor_id': rec.vendor_id.id,
                        'product_id': rec.product_id.id,
                        'station_id': rec.station_id.id,
                        'date': rec.date.date(),
                        'total_freight': 0.0,
                    })

            # --- Create Vendor Bill (account.move) ---
            invoice_vals = {
                'move_type': 'in_invoice',
                'partner_id': rec.vendor_id.id,
                'invoice_date': rec.date.date(),
                'ref': rec.delivery_note,
                'currency_id': rec.currency_id.id,
                'invoice_line_ids': [(0, 0, {
                    'product_id': rec.product_id.id,
                    'name': 'Fuel Delivery: %s' % rec.name,
                    'quantity': rec.qty_received,
                    'price_unit': rec.unit_cost,
                    'fuel_vendor_price_id': price_record.id if price_record else False,
                })],
            }
            invoice = self.env['account.move'].create(invoice_vals)
            rec.invoice_id = invoice.id

            rec.state = 'confirmed'

    def action_cancel(self):
        for rec in self:
            if rec.state == 'confirmed':
                raise UserError(_('Cannot cancel a confirmed delivery because stock moves have already been validated. Please process a manual return in the Inventory module.'))
            rec.state = 'cancel'

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_backfill_vendor_prices(self):
        """ Creates vendor price history from confirmed deliveries. """
        count = 0
        for rec in self.filtered(lambda d: d.state not in ('draft', 'cancel') and d.vendor_id and d.product_id and d.unit_cost):
            existing = self.env['fuel.vendor.price'].search([
                ('vendor_id', '=', rec.vendor_id.id),
                ('product_id', '=', rec.product_id.id),
                ('station_id', '=', rec.station_id.id),
                ('date', '=', rec.date.date())
            ], limit=1)
            if not existing:
                existing = self.env['fuel.vendor.price'].create({
                    'vendor_id': rec.vendor_id.id,
                    'product_id': rec.product_id.id,
                    'station_id': rec.station_id.id,
                    'date': rec.date.date(),
                    'total_freight': 0.0,
                })
            # If an invoice exists for this delivery, link its lines to the price record
            if rec.invoice_id and existing:
                rec.invoice_id.invoice_line_ids.write({'fuel_vendor_price_id': existing.id})
                count += 1
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('Successfully backfilled %s vendor prices.') % count,
                'sticky': False,
                'type': 'success',
            }
        }

# --- Compatibility Patch for Third-Party Modules ---
class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # Polyfill for a field removed in Odoo 18 that breaks older modules (like fuel_trading)
    move_ids_without_package = fields.One2many(
        'stock.move', related='move_ids', 
        string="Moves without package (Compatibility)"
    )
