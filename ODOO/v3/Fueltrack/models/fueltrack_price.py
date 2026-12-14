# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Categorías maestras válidas que el backend puede enviar.
# Si llega algo fuera de esta lista, el fallback es 'Products'.
# Categorías activas en la API (actualizado 2026-08-28 via discover_categories.py)
# Ejecuta discover_categories.py para re-verificar si la API agrega nuevas categorías.
VALID_CATEGORIES = {
    'Biofuel',
    'Coal',
    'Crude',
    'Crudos',          # en español — tickers latinoamericanos
    'Currencies',      # divisas / FX
    'Destilados',      # en español — destilados de petróleo
    'Electricity',
    'Emissions',
    'Energy Services',
    'Fertilizer',
    'Freight',
    'Gases',           # gases industriales/naturales
    'Gasolinas',       # en español — gasolinas retail
    'Hydrogen',
    'Industrials',     # industriales
    'Infrastructure',
    'Macro',
    'Metals',
    'Natural gas',
    'Nuclear',
    'Prices',          # categoría EIA history
    'Products',
}


def normalize_category(raw):
    """Devuelve la categoría si es válida, o 'Products' como fallback."""
    if not raw:
        return 'Products'
    raw = str(raw).strip()
    # Búsqueda insensible a capitalización
    for v in VALID_CATEGORIES:
        if v.lower() == raw.lower():
            return v
    _logger.warning("[FUELTRACK] Categoría desconocida '%s', usando 'Products' como fallback.", raw)
    return 'Products'


class FueltrackPrice(models.Model):
    _name = 'fueltrack.price'
    _description = 'FuelTrack Commodity Price'
    _order = 'category, name'
    _rec_name = 'name'

    ticker = fields.Char(
        string='Ticker',
        required=True,
        index=True,
        help='Código identificador único del commodity (ej: US_CA, DCOILBRENTEU)',
    )
    name = fields.Char(
        string='Name',
        required=True,
        help='Nombre completo del commodity (ej: Diesel Retail (California - AAA))',
    )
    category = fields.Char(
        string='Category',
        default='Products',
        index=True,
        help='Categoría maestra del commodity (ej: Crude, Products, Macro)',
    )
    subcategory = fields.Char(
        string='Subcategory',
        index=True,
        help='Subcategoría opcional (ej: Retail, Wholesale, Spot Price)',
    )
    price = fields.Float(
        string='Price',
        digits=(12, 4),
        help='Precio actual del commodity',
    )
    change_pct = fields.Float(
        string='Change %',
        digits=(8, 2),
        help='Porcentaje de cambio',
    )
    direction = fields.Selection(
        [('up', '↑ Up'), ('down', '↓ Down'), ('flat', '→ Flat')],
        string='Direction',
    )
    unit = fields.Char(
        string='Unit',
        help='Unidad de medida (ej: USD/bbl, USD/gal)',
    )
    source = fields.Char(
        string='Source',
        help='Fuente de datos (ej: EIA, OilPrice, FRED)',
    )
    api_updated_at = fields.Datetime(
        string='API Updated At',
        help='Fecha de actualización reportada por la API',
    )
    last_sync = fields.Datetime(
        string='Last Sync',
        readonly=True,
        help='Última vez que este registro se sincronizó desde Odoo',
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('ticker_unique',
         'unique(ticker)',
         'Ya existe un precio registrado para este ticker. El ticker debe ser único.')
    ]

