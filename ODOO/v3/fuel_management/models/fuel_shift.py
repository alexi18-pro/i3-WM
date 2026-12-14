from odoo import models, fields, api, _
from odoo.exceptions import UserError

class FuelShiftDefinition(models.Model):
    _name = 'fuel.shift.definition'
    _description = 'Shift Definition'

    name = fields.Char(string='Shift Name', required=True)
    start_time = fields.Float(string='Start Time')
    end_time = fields.Float(string='End Time')
    active = fields.Boolean(default=True)


class FuelShift(models.Model):
    _name = 'fuel.shift'
    _description = 'Fuel Shift'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'
    _order = 'date desc, id desc'

    name = fields.Char(string='Shift Reference', required=True, copy=False, default='New')
    station_id = fields.Many2one('fuel.station', string='Station', required=True, tracking=True)
    shift_definition_id = fields.Many2one('fuel.shift.definition', string='Shift Type', tracking=True)
    date = fields.Date(string='Date', required=True, default=fields.Date.today, tracking=True)
    attendant_id = fields.Many2one('hr.employee', string='Attendant', tracking=True)
    supervisor_id = fields.Many2one('res.users', string='Supervisor')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('open', 'In Progress'),
        ('closed', 'Closed'),
        ('validated', 'Validated'),
    ], string='Status', default='draft', tracking=True)
    notes = fields.Text(string='Notes')

    meter_reading_ids = fields.One2many('fuel.meter.reading', 'shift_id', string='Meter Readings')
    dip_reading_ids = fields.One2many('fuel.dip.reading', 'shift_id', string='Dip Readings')

    total_dispensed = fields.Float(string='Total Dispensed (Gal)', compute='_compute_totals', store=True)
    total_sales_amount = fields.Float(string='Total Sales', compute='_compute_totals', store=True, digits='Account')
    currency_id = fields.Many2one('res.currency', related='station_id.company_id.currency_id')
    picking_id = fields.Many2one('stock.picking', string='Delivery Order', readonly=True, copy=False)
    invoice_id = fields.Many2one('account.move', string='Customer Invoice', readonly=True, copy=False)
    
    cash_collected = fields.Float(string='Cash/Payments Collected', digits='Account')
    cash_variance = fields.Float(string='Cash Over/Short', compute='_compute_cash_variance', store=True, digits='Account')
    variance_move_id = fields.Many2one('account.move', string='Variance Journal Entry', readonly=True, copy=False)

    @api.depends('total_sales_amount', 'cash_collected')
    def _compute_cash_variance(self):
        for rec in self:
            rec.cash_variance = rec.cash_collected - rec.total_sales_amount

    @api.depends('meter_reading_ids.dispensed_qty', 'meter_reading_ids.total_amount')
    def _compute_totals(self):
        for rec in self:
            rec.total_dispensed = sum(rec.meter_reading_ids.mapped('dispensed_qty'))
            rec.total_sales_amount = sum(rec.meter_reading_ids.mapped('total_amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('fuel.shift') or 'New'
        return super().create(vals_list)

    def action_open(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft shifts can be opened.'))
            rec.state = 'open'

    def action_close(self):
        for rec in self:
            if rec.state != 'open':
                raise UserError(_('Only open shifts can be closed.'))
            rec.state = 'closed'

    def action_validate(self):
        for rec in self:
            if rec.state != 'closed':
                raise UserError(_('Only closed shifts can be validated.'))
            
            # 1. Create Stock Picking (Delivery Order) to deduct inventory
            if rec.meter_reading_ids:
                picking_type = self.env.ref('stock.picking_type_out', raise_if_not_found=False)
                customer_location = self.env.ref('stock.stock_location_customers', raise_if_not_found=False)
                
                if picking_type and customer_location:
                    moves_data = []
                    for reading in rec.meter_reading_ids:
                        if reading.dispensed_qty > 0:
                            tank = reading.nozzle_id.tank_id
                            if not tank or not tank.location_id:
                                raise UserError(_("Nozzle '%s' is not linked to a Tank or the Tank has no Stock Location.") % reading.nozzle_id.name)
                            
                            moves_data.append({
                                'description_picking': 'Sale %s - %s' % (rec.name, reading.nozzle_id.name),
                                'product_id': reading.product_id.id,
                                'product_uom_qty': reading.dispensed_qty,
                                'product_uom': reading.product_id.uom_id.id,
                                'location_id': tank.location_id.id,
                                'location_dest_id': customer_location.id,
                            })
                    
                    if moves_data:
                        first_tank_loc = rec.meter_reading_ids[0].nozzle_id.tank_id.location_id
                        picking = self.env['stock.picking'].sudo().create({
                            'picking_type_id': picking_type.id,
                            'location_id': first_tank_loc.id,
                            'location_dest_id': customer_location.id,
                            'origin': rec.name,
                        })
                        
                        for move_vals in moves_data:
                            move_vals['picking_id'] = picking.id
                            self.env['stock.move'].sudo().create(move_vals)
                        
                        picking.action_confirm()
                        picking.action_assign()
                        for move in picking.move_ids:
                            move.quantity = move.product_uom_qty
                            if hasattr(move, 'picked'):
                                move.picked = True
                        try:
                            with self.env.cr.savepoint():
                                picking.button_validate()
                        except Exception as e:
                            pass 
                        
                        rec.picking_id = picking.id
                        
            # 2. Create Customer Invoice
            if rec.total_sales_amount > 0:
                partner = self.env['res.partner'].search([('name', '=', 'Público en General')], limit=1)
                if not partner:
                    partner = self.env['res.partner'].create({'name': 'Público en General'})

                invoice_lines = []
                for reading in rec.meter_reading_ids:
                    if reading.dispensed_qty > 0:
                        invoice_lines.append((0, 0, {
                            'product_id': reading.product_id.id,
                            'name': 'Shift Sale: %s' % reading.nozzle_id.name,
                            'quantity': reading.dispensed_qty,
                            'price_unit': reading.unit_price,
                        }))
                
                if invoice_lines:
                    invoice = self.env['account.move'].create({
                        'move_type': 'out_invoice',
                        'partner_id': partner.id,
                        'invoice_date': rec.date,
                        'ref': rec.name,
                        'currency_id': rec.currency_id.id,
                        'invoice_line_ids': invoice_lines,
                    })
                    rec.invoice_id = invoice.id

            # 3. Create Over/Short Journal Entry
            if rec.cash_variance != 0.0:
                if not rec.station_id.shift_journal_id or not rec.station_id.cash_difference_account_id:
                    raise UserError(_("Please configure the Shift Journal and Cash Difference Account on the Station to post variances."))
                
                # Determine default liquidity/cash account from journal
                cash_account_id = rec.station_id.shift_journal_id.default_account_id.id
                if not cash_account_id:
                    raise UserError(_("The Shift Journal must have a Default Account configured."))

                variance_lines = []
                if rec.cash_variance > 0:
                    # Cash Over: Debit Cash, Credit Difference
                    variance_lines.append((0, 0, {'account_id': cash_account_id, 'name': 'Cash Over', 'debit': abs(rec.cash_variance), 'credit': 0.0}))
                    variance_lines.append((0, 0, {'account_id': rec.station_id.cash_difference_account_id.id, 'name': 'Cash Over', 'debit': 0.0, 'credit': abs(rec.cash_variance)}))
                else:
                    # Cash Short: Debit Difference, Credit Cash
                    variance_lines.append((0, 0, {'account_id': rec.station_id.cash_difference_account_id.id, 'name': 'Cash Short', 'debit': abs(rec.cash_variance), 'credit': 0.0}))
                    variance_lines.append((0, 0, {'account_id': cash_account_id, 'name': 'Cash Short', 'debit': 0.0, 'credit': abs(rec.cash_variance)}))

                variance_move = self.env['account.move'].create({
                    'move_type': 'entry',
                    'journal_id': rec.station_id.shift_journal_id.id,
                    'date': rec.date,
                    'ref': f"Over/Short - {rec.name}",
                    'line_ids': variance_lines,
                })
                rec.variance_move_id = variance_move.id

            rec.state = 'validated'

    def action_reset_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_print_report(self):
        return self.env.ref('fuel_management.action_report_fuel_shift').report_action(self)
