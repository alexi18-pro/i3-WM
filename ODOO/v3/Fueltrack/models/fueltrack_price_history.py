# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class FueltrackPriceHistory(models.Model):
    _name = 'fueltrack.price.history'
    _description = 'FuelTrack Commodity Price History'
    _order = 'date desc, ticker'
    _rec_name = 'name'

    ticker = fields.Char(
        string='Ticker',
        required=True,
        index=True,
        help='Código identificador del commodity (ej: EIA-RETAIL-EPMR-NUS)',
    )
    name = fields.Char(
        string='Name',
        required=True,
        help='Nombre del commodity (ej: U.S. Regular Gasoline Retail Price)',
    )
    date = fields.Date(
        string='Date',
        required=True,
        index=True,
        help='Fecha del dato reportado',
    )
    price = fields.Float(
        string='Price',
        digits=(12, 4),
        help='Precio del commodity',
    )
    price_low = fields.Float(
        string='Price Low',
        digits=(12, 4),
        help='Precio mínimo del periodo (si aplica)',
    )
    price_high = fields.Float(
        string='Price High',
        digits=(12, 4),
        help='Precio máximo del periodo (si aplica)',
    )
    category = fields.Char(
        string='Category',
        index=True,
        help='Categoría reportada (ej: Prices)',
    )
    source = fields.Char(
        string='Source',
        help='Fuente de datos (ej: EIA)',
    )
    extracted_at = fields.Datetime(
        string='Extracted At',
        help='Fecha de extracción reportada por la API',
    )
    last_sync = fields.Datetime(
        string='Last Sync',
        readonly=True,
        help='Última vez que este registro se sincronizó desde Odoo',
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('ticker_date_unique',
         'unique(ticker, date)',
         'Ya existe un precio para este ticker en la misma fecha.')
    ]
