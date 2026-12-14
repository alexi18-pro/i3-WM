from odoo import models, fields, api, _

class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    dest_customer_id = fields.Many2one('res.partner', string=_('Deliver to Customer'))
    freight_amount = fields.Float(string=_('Freight Amount'), help="Amount to distribute in the sale unit price")

    def action_create_sale_order(self):
        for order in self:
            if not order.dest_customer_id:
                continue
            # Calculate markup per unit
            total_qty = sum(line.product_qty for line in order.order_line if not line.display_type)
            markup_per_unit = (order.freight_amount / total_qty) if total_qty else 0.0

            # Build order lines
            order_lines = [(0, 0, {
                'product_id': line.product_id.id,
                'product_uom_qty': line.product_qty,
                'product_uom': line.product_uom.id,
                'price_unit': line.price_unit + markup_per_unit,
            }) for line in order.order_line if not line.display_type]
            
            # Add freight as a visual section if there's a freight amount
            if order.freight_amount:
                order_lines.append((0, 0, {
                    'display_type': 'line_section',
                    'name': f'💰 Freight Added: ${order.freight_amount:,.2f}',
                }))

            self.env['sale.order'].create({
                'partner_id': order.dest_customer_id.id,
                'origin': order.name, 
                'freight_added_amount': order.freight_amount,
                'order_line': order_lines
            })

    def action_view_sale_orders(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Related Sales',
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.dest_customer_id.id)], # Filter by destination customer
            'context': {'default_partner_id': self.dest_customer_id.id}
        }