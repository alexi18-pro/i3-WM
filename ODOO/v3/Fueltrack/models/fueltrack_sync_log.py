# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class FueltrackSyncLog(models.Model):
    _name = 'fueltrack.sync.log'
    _description = 'FuelTrack Sync Log'
    _order = 'sync_date desc'
    _rec_name = 'display_name'

    config_id = fields.Many2one(
        'fueltrack.config',
        string='Configuration',
        required=True,
        index=True,
        ondelete='cascade',
    )
    sync_date = fields.Datetime(
        string='Sync Date',
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    status = fields.Selection(
        [('success', 'Success'), ('error', 'Error'), ('partial', 'Partial')],
        string='Status',
        required=True,
        index=True,
    )
    source = fields.Selection(
        [('cron', 'CRON'), ('manual', 'Manual'), ('wizard', 'Wizard')],
        string='Source',
        default='manual',
    )
    message = fields.Text(
        string='Summary',
    )
    details = fields.Text(
        string='Details (JSON)',
        help='Detalles completos en formato JSON',
    )
    errors = fields.Text(
        string='Errors',
    )
    display_name = fields.Char(
        string='Name',
        compute='_compute_display_name',
        store=True,
    )

    @api.depends('sync_date', 'status', 'source')
    def _compute_display_name(self):
        for rec in self:
            date_str = rec.sync_date.strftime('%Y-%m-%d %H:%M') if rec.sync_date else '?'
            status = (rec.status or '').upper()
            source = (rec.source or '').upper()
            rec.display_name = f"[{source}] {date_str} — {status}"
