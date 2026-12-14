# -*- coding: utf-8 -*-
from odoo import models, fields, api


class AccountMove(models.Model):
    """
    Extend account.move (invoice) to expose the custom 'Invoice Number'
    stored on the originating sale order (x_studio_invoice_number).

    The field is purely computed/read-only and is used only in the
    invoice PDF report template.
    """
    _inherit = 'account.move'

    sale_invoice_number = fields.Char(
        string='Invoice Number',
        compute='_compute_sale_invoice_number',
        store=False,
    )

    @api.depends('invoice_line_ids')
    def _compute_sale_invoice_number(self):
        for move in self:
            invoice_number = False
            # Navigate through invoice lines → sale order lines → sale order
            # to find the originating sale order's x_studio_invoice_number.
            for line in move.invoice_line_ids:
                for sale_line in line.sale_line_ids:
                    val = sale_line.order_id.x_studio_invoice_number
                    if val:
                        invoice_number = val
                        break
                if invoice_number:
                    break
            move.sale_invoice_number = invoice_number
