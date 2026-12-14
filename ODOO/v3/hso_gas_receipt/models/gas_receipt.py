from odoo import models, fields, api, _
from odoo.exceptions import UserError

class GasReceipt(models.Model):
    _name = 'hso.gas.receipt'
    _description = 'Gas Receipt'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Receipt Number', required=True, copy=False, readonly=True, index=True, default=lambda self: _('New'))
    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    date = fields.Date(string='Date', default=fields.Date.context_today, required=True, tracking=True)
    
    # Header fields from image
    dealer = fields.Char(string='Dealer')
    order_no = fields.Char(string='Order No.')
    payment_type = fields.Selection([
        ('cash', 'Cash'),
        ('charge', 'Charge'),
        ('collection', 'Collection')
    ], string='Payment Type', default='cash')
    
    delivered_by = fields.Char(string='Delivered By')
    
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    
    line_ids = fields.One2many('hso.gas.receipt.line', 'receipt_id', string='Receipt Lines')
    
    amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True, compute='_compute_amounts', tracking=True)
    amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_compute_amounts')
    amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_compute_amounts', tracking=True)
    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)

    @api.depends('line_ids.price_subtotal', 'line_ids.price_total')
    def _compute_amounts(self):
        for record in self:
            amount_untaxed = sum(record.line_ids.mapped('price_subtotal'))
            amount_total = sum(record.line_ids.mapped('price_total'))
            record.update({
                'amount_untaxed': amount_untaxed,
                'amount_tax': amount_total - amount_untaxed,
                'amount_total': amount_total,
            })

    def action_confirm(self):
        for record in self:
            if not record.line_ids:
                raise UserError(_("Cannot confirm a receipt without lines."))
            if record.name == _('New'):
                record.name = self.env['ir.sequence'].next_by_code('hso.gas.receipt') or _('New')
            record.write({'state': 'confirmed'})

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_draft(self):
        self.write({'state': 'draft'})

    def unlink(self):
        for record in self:
            if record.state != 'draft' and not self.env.user.has_group('hso_gas_receipt.group_gas_receipt_manager'):
                raise UserError(_("You cannot delete a confirmed receipt. Only managers can do this."))
        return super(GasReceipt, self).unlink()
