from odoo import models, fields, api, _

class TmsLoad(models.Model):
    _name = 'tms.load'
    _description = 'TMS Load'
    # Remove mail inherit to remove chatter

    name = fields.Char(string=_('Reference'), required=True, readonly=True, default='New')
    @api.model
    def _expand_states(self, states, domain, order=None):
        return [key for key, val in type(self).state.selection]

    state = fields.Selection([
        ('draft', _('Draft')),
        ('tendered', _('Dispatched')),
        ('in_transit', _('In Transit')),
        ('delivered', _('Delivered')),
        ('cancel', _('Cancelled')),
    ], string=_('Status'), default='draft', group_expand='_expand_states')

    origin_so_id = fields.Many2one('sale.order', string=_('Sales Order'), readonly=True)
    customer_id = fields.Many2one('res.partner', string=_('Customer'), related='origin_so_id.partner_id', store=True)
    delivery_info = fields.Char(string=_('Delivery Address'), related='customer_id.contact_address')
    vehicle_id = fields.Many2one('fleet.vehicle', string=_('Vehicle / Truck'))
    driver_id = fields.Many2one('res.partner', string=_('Driver'), related='vehicle_id.driver_id', store=True)
    line_ids = fields.One2many('tms.load.line', 'load_id', string=_('Load Lines'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('tms.load') or 'New'
        return super().create(vals_list)

    def action_tender(self):
        self.state = 'tendered'

    def action_transit(self):
        self.state = 'in_transit'

    def action_done(self):
        self.state = 'delivered'

class TmsLoadLine(models.Model):
    _name = 'tms.load.line'
    _description = 'TMS Load Line'

    load_id = fields.Many2one('tms.load', string=_('Load'))
    product_id = fields.Many2one('product.product', string=_('Product'), required=True)
    quantity = fields.Float(string=_('Quantity'))
    uom_id = fields.Many2one('uom.uom', string=_('Unit'), related='product_id.uom_id')