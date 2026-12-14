# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class FueltrackNews(models.Model):
    _name = 'fueltrack.news'
    _description = 'FuelTrack Market Intelligence / News'
    _order = 'timestamp desc'
    _rec_name = 'title'

    api_id = fields.Integer(
        string='API ID',
        index=True,
        help='ID único del reporte en la API de FuelTrack',
    )
    title = fields.Char(
        string='Title',
        required=True,
    )
    body = fields.Text(
        string='Body',
    )
    source = fields.Char(
        string='Source',
        help='Fuente del reporte (ej: EIA)',
    )
    timestamp = fields.Datetime(
        string='Published',
        index=True,
    )
    last_sync = fields.Datetime(
        string='Last Sync',
        readonly=True,
    )
    active = fields.Boolean(default=True)
