from odoo import models, fields, api

class GasReceiptLine(models.Model):
    _name = 'hso.gas.receipt.line'
    _description = 'Gas Receipt Line'
    _order = 'sequence, id'

    receipt_id = fields.Many2one('hso.gas.receipt', string='Receipt Reference', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    product_id = fields.Many2one('product.product', string='Product', required=True)
    product_uom_id = fields.Many2one('uom.uom', string='Unit of Measure')
    name = fields.Text(string='Description', required=True)
    quantity = fields.Float(string='Quantity', default=1.0, digits='Product Unit of Measure')
    price_unit = fields.Float(string='Unit Price', digits='Product Price')
    tax_ids = fields.Many2many('account.tax', string='Taxes')
    
    currency_id = fields.Many2one(related='receipt_id.currency_id')
    price_subtotal = fields.Monetary(string='Subtotal', compute='_compute_amount', store=True)
    price_total = fields.Monetary(string='Total', compute='_compute_amount', store=True)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.name = self.product_id.get_product_multiline_description_sale()
            self.price_unit = self.product_id.lst_price
            self.product_uom_id = self.product_id.uom_id

    @api.depends('quantity', 'price_unit', 'tax_ids', 'currency_id')
    def _compute_amount(self):
        for line in self:
            taxes = line.tax_ids.compute_all(line.price_unit, line.currency_id, line.quantity, product=line.product_id, partner=line.receipt_id.partner_id)
            line.update({
                'price_subtotal': taxes['total_excluded'],
                'price_total': taxes['total_included'],
            })
