from odoo import models, fields, api, _

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    freight_added_amount = fields.Float(string=_('Freight Added'), readonly=True)
    tms_load_count = fields.Integer(compute='_compute_tms_load_count')
    vehicle_id = fields.Many2one('fleet.vehicle', string=_('Vehicle'))

    def _compute_tms_load_count(self):
        for order in self:
            order.tms_load_count = self.env['tms.load'].search_count([('origin_so_id', '=', order.id)])

    def action_create_tms_load(self):
        for order in self:
            load = self.env['tms.load'].create({
                'origin_so_id': order.id,
                'vehicle_id': order.vehicle_id.id,
                'line_ids': [(0, 0, {
                    'product_id': line.product_id.id,
                    'quantity': line.product_uom_qty,
                    'uom_id': line.product_uom.id,
                }) for line in order.order_line if not line.display_type]
            })
            order.message_post(body=f"TMS Dispatch {load.name} created.")

    def action_view_tms_loads(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'TMS Dispatches',
            'res_model': 'tms.load',
            'view_mode': 'kanban,list,form',
            'domain': [('origin_so_id', '=', self.id)],
        }