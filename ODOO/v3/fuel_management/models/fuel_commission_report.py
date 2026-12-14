from odoo import models, fields, api, _
from odoo.exceptions import UserError
import calendar
from datetime import date

class FuelCommissionReport(models.Model):
    _name = 'fuel.commission.report'
    _description = 'Commission Report'
    _order = 'period_year desc, period_month desc, station_id'

    name = fields.Char(string='Report Ref', compute='_compute_name', store=True)
    period_month = fields.Selection([
        ('01', 'January'), ('02', 'February'), ('03', 'March'), ('04', 'April'),
        ('05', 'May'), ('06', 'June'), ('07', 'July'), ('08', 'August'),
        ('09', 'September'), ('10', 'October'), ('11', 'November'), ('12', 'December')
    ], string='Month', required=True)
    period_year = fields.Char(string='Year', required=True, default=lambda self: str(fields.Date.context_today(self).year))
    
    station_id = fields.Many2one('fuel.station', string='Store ID (Station)', required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done')
    ], string='Status', default='draft')

    line_ids = fields.One2many('fuel.commission.report.line', 'report_id', string='Sales Detail')
    
    available_dealer_ids = fields.Many2many('res.partner', related='station_id.dealer_ids')
    dealer_id = fields.Many2one('res.partner', string='Dealer / Partner', required=False)
    move_id = fields.Many2one('account.move', string='Vendor Bill', readonly=True, copy=False)
    
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)

    # Commission Totals (Computed from lines)
    total_gallons_sold = fields.Float(string='Gallons Sold', compute='_compute_totals', store=True)
    total_sales_dollars = fields.Float(string='Sales Dollars $', compute='_compute_totals', store=True)
    total_gross_margin = fields.Float(string='Gross Margin $', compute='_compute_totals', store=True)
    dealer_gross_commission = fields.Float(string='Dealer Gross Commission $', compute='_compute_totals', store=True)

    # Credit Card Data (Manual inputs and computes)
    cc_amount_submitted = fields.Float(string='Total Amount Submitted $')
    cc_fees = fields.Float(string='Fees $', compute='_compute_cc_fees', store=True, readonly=False) # Editable but defaults to 3%
    cc_amount_processed = fields.Float(string='Total Amount Processed $', compute='_compute_cc_processed', store=True)
    
    fuel_credit_fee = fields.Float(string='Fuel Credit Fee $')
    fuel_credit_fee_split = fields.Float(string='Fuel Credit Fee Split $', compute='_compute_fee_split', store=True)
    non_fuel_credit_fee = fields.Float(string='Non Fuel Credit Fee $')
    
    # Dealer Fees
    dealer_fees_total = fields.Float(string='Dealer Fees $', compute='_compute_dealer_fees', store=True)
    network_fees = fields.Float(string='Network Fees $')
    
    # Final Due
    amount_due = fields.Float(string='Amount Due $', compute='_compute_amount_due', store=True)

    @api.depends('period_month', 'period_year', 'station_id')
    def _compute_name(self):
        for rec in self:
            if rec.period_month and rec.period_year and rec.station_id:
                month_abbr = dict(self._fields['period_month'].selection).get(rec.period_month)[:3].lower()
                year_short = rec.period_year[-2:]
                rec.name = f"{rec.station_id.name} - {month_abbr}-{year_short}"
            else:
                rec.name = "New Report"

    @api.depends('line_ids.gallons_sold', 'line_ids.sales_dollars', 'line_ids.gross_margin', 'line_ids.commission_due')
    def _compute_totals(self):
        for rec in self:
            rec.total_gallons_sold = sum(rec.line_ids.mapped('gallons_sold'))
            rec.total_sales_dollars = sum(rec.line_ids.mapped('sales_dollars'))
            rec.total_gross_margin = sum(rec.line_ids.mapped('gross_margin'))
            rec.dealer_gross_commission = sum(rec.line_ids.mapped('commission_due'))

    @api.depends('cc_amount_submitted')
    def _compute_cc_fees(self):
        for rec in self:
            # The user screenshot says "Activate a 3% fee on the invoice"
            if not rec.cc_fees:
                 rec.cc_fees = rec.cc_amount_submitted * 0.03
                 
    @api.depends('cc_amount_submitted', 'cc_fees')
    def _compute_cc_processed(self):
        for rec in self:
            rec.cc_amount_processed = rec.cc_amount_submitted - rec.cc_fees

    @api.depends('fuel_credit_fee')
    def _compute_fee_split(self):
        for rec in self:
            # As per user input: "fee tambien me imagino que es el 50%"
            rec.fuel_credit_fee_split = rec.fuel_credit_fee * 0.50

    @api.depends('fuel_credit_fee_split', 'non_fuel_credit_fee')
    def _compute_dealer_fees(self):
        for rec in self:
            rec.dealer_fees_total = rec.fuel_credit_fee_split + rec.non_fuel_credit_fee

    @api.depends('dealer_gross_commission', 'dealer_fees_total', 'network_fees')
    def _compute_amount_due(self):
        for rec in self:
            rec.amount_due = rec.dealer_gross_commission - rec.dealer_fees_total - rec.network_fees

    def action_generate_lines(self):
        self.ensure_one()
        # Find all shifts in this month/year for this station
        try:
            year = int(self.period_year)
            month = int(self.period_month)
            start_date = date(year, month, 1)
            end_date = date(year, month, calendar.monthrange(year, month)[1])
        except ValueError:
            raise UserError(_("Invalid year or month format."))
            
        shifts = self.env['fuel.shift'].search([
            ('station_id', '=', self.station_id.id),
            ('date', '>=', start_date),
            ('date', '<=', end_date),
            ('state', 'in', ['closed', 'validated']) # Only take completed shifts
        ])
        
        # Aggregate by product
        data_by_product = {}
        for shift in shifts:
            for meter in shift.meter_reading_ids:
                if not meter.product_id: continue
                prod_id = meter.product_id.id
                if prod_id not in data_by_product:
                    data_by_product[prod_id] = {'gallons': 0.0, 'sales': 0.0}
                data_by_product[prod_id]['gallons'] += meter.dispensed_qty
                data_by_product[prod_id]['sales'] += meter.total_amount
                
        # Clear existing lines
        self.line_ids.unlink()
        
        new_lines = []
        for prod_id, data in data_by_product.items():
            # Find Weighted Cost from fuel.vendor.price
            prices = self.env['fuel.vendor.price'].search([
                ('station_id', '=', self.station_id.id),
                ('product_id', '=', prod_id),
                ('date', '>=', start_date),
                ('date', '<=', end_date)
            ])
            weighted_cost = 0.0
            if prices:
                # Use average weighted cost if multiple
                weighted_cost = sum(prices.mapped('weighted_cost')) / len(prices)
            
            # Find Commission Rate
            rate_record = self.env['fuel.commission.rate'].search([
                ('station_id', '=', self.station_id.id),
                ('product_id', '=', prod_id)
            ], limit=1)
            
            commission_rate = rate_record.commission_rate if rate_record else 0.0
            commission_type = rate_record.commission_type if rate_record else 'gross_margin'
            
            # Calculates
            gallons = data['gallons']
            sales = data['sales']
            avg_retail = sales / gallons if gallons else 0.0
            margin_per_gal = avg_retail - weighted_cost
            gross_margin = margin_per_gal * gallons
            
            if commission_type == 'gross_margin':
                commission_due = gross_margin * commission_rate
            else:
                commission_due = gallons * commission_rate

            new_lines.append((0, 0, {
                'product_id': prod_id,
                'gallons_sold': gallons,
                'sales_dollars': sales,
                'avg_retail': avg_retail,
                'weighted_cost': weighted_cost,
                'margin_per_gal': margin_per_gal,
                'gross_margin': gross_margin,
                'commission_rate': commission_rate,
                'commission_type': commission_type,
                'commission_due': commission_due
            }))
            
        self.write({'line_ids': new_lines})
        
    def action_confirm(self):
        self.state = 'done'
        
    def action_reset(self):
        self.state = 'draft'

    def action_create_invoice(self):
        self.ensure_one()
        if self.move_id:
            raise UserError(_("A vendor bill has already been created for this report."))
        if not self.dealer_id:
            raise UserError(_("Please assign a Dealer/Partner to the Station before creating a bill."))
        if self.amount_due <= 0:
            raise UserError(_("The Amount Due must be greater than zero to create a Vendor Bill."))

        invoice_lines = []
        
        # Line 1: Dealer Gross Commission (Positive Expense)
        if self.dealer_gross_commission > 0:
            invoice_lines.append((0, 0, {
                'name': f'Gross Commission - {self.name}',
                'quantity': 1,
                'price_unit': self.dealer_gross_commission,
            }))
            
        # Line 2: Dealer CC Fees (Negative Expense / Recovery)
        if self.dealer_fees_total > 0:
            invoice_lines.append((0, 0, {
                'name': f'Credit Card Fees Recovery - {self.name}',
                'quantity': 1,
                'price_unit': -self.dealer_fees_total,
            }))
            
        # Line 3: Network Fees (Negative Expense / Recovery)
        if self.network_fees > 0:
            invoice_lines.append((0, 0, {
                'name': f'Network Fees Recovery - {self.name}',
                'quantity': 1,
                'price_unit': -self.network_fees,
            }))

        move_vals = {
            'move_type': 'in_invoice',
            'partner_id': self.dealer_id.id,
            'invoice_date': fields.Date.context_today(self),
            'ref': self.name,
            'invoice_line_ids': invoice_lines,
        }

        move = self.env['account.move'].create(move_vals)
        self.move_id = move.id

    def action_view_invoice(self):
        self.ensure_one()
        if not self.move_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vendor Bill',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.move_id.id,
        }

class FuelCommissionReportLine(models.Model):
    _name = 'fuel.commission.report.line'
    _description = 'Commission Report Line'
    
    report_id = fields.Many2one('fuel.commission.report', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product')
    
    gallons_sold = fields.Float(string='Gallons Sold', digits='Volume')
    sales_dollars = fields.Float(string='Sales Dollars $')
    
    avg_retail = fields.Float(string='Avg Retail $/Gal', digits=(16, 5))
    weighted_cost = fields.Float(string='Weighted Cost $/Gal', digits=(16, 5))
    margin_per_gal = fields.Float(string='Margin $/Gal', digits=(16, 5))
    
    gross_margin = fields.Float(string='Gross Margin $')
    
    commission_rate = fields.Float(string='Rate', digits=(16, 4))
    commission_type = fields.Selection([
        ('gross_margin', 'Gross Margin %'),
        ('cents_gal', 'Cents/Gallon'),
    ], string='Type')
    
    commission_due = fields.Float(string='Commission Due')
