# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
import logging

_logger = logging.getLogger(__name__)


class EcogreenTank(models.Model):
    _name = 'ecogreen.tank'
    _description = 'Ecogreen Tank'
    _rec_name = 'name'
    _order = 'name'

    # Identificación
    name = fields.Char(string="Tank Name / TankID", required=True, index=True)  # TankID
    esn = fields.Char(string="ESN", required=True, index=True)
    _sql_constraints = [
        ('esn_uniq', 'unique(esn)', 'ESN must be unique.'),
    ]

    # Producto / ubicación
    product = fields.Char(string="Product")
    latitude = fields.Float(string="Latitude")
    longitude = fields.Float(string="Longitude")

    # Capacidad y estado actual
    capacity = fields.Float(string="Capacity")
    qty_in_tank = fields.Float(string="Quantity In Tank")
    percent_full = fields.Float(string="Percent Full")
    reading_inches = fields.Float(string="Reading Inches")  # <-- NUEVO

    # Métricas de operación
    avg_daily_usage = fields.Float(string="Avg Daily Usage")
    battery = fields.Float(string="Battery")
    last_drop_percent = fields.Float(string="Last Drop %")
    days_to_empty = fields.Float(string="Days To Empty")

    # Fechas de lectura
    reading_date = fields.Datetime(string="Reading Date")
    imported_date = fields.Datetime(string="Imported Date")

    # Historial de lecturas
    reading_ids = fields.One2many('ecogreen.tank.reading', 'tank_id', string="Readings")


class EcogreenTankReading(models.Model):
    _name = 'ecogreen.tank.reading'
    _description = 'Ecogreen Tank Reading'
    _order = 'reading_date desc, id desc'

    tank_id = fields.Many2one('ecogreen.tank', required=True, ondelete='cascade')
    esn = fields.Char(string="ESN", index=True)
    tank_name = fields.Char(string="Tank Name")

    # Lectura puntual (histórica)
    quantity_in_tank = fields.Float(string="Quantity In Tank")
    capacity = fields.Float(string="Capacity")
    percent_full = fields.Float(string="Percent Full")
    reading_inches = fields.Float(string="Reading Inches")
    reading_date = fields.Datetime(string="Reading Date")
    imported_date = fields.Datetime(string="Imported Date")

    # Extras / metadata
    product = fields.Char(string="Product")
    latitude = fields.Float(string="Latitude")
    longitude = fields.Float(string="Longitude")
    avg_daily_usage = fields.Float(string="Avg Daily Usage")
    battery = fields.Float(string="Battery")
    last_drop_percent = fields.Float(string="Last Drop %")
    days_to_empty = fields.Float(string="Days To Empty")
