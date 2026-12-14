# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class FueltrackProduct(models.Model):
    _name = 'fueltrack.product'
    _description = 'FuelTrack Product / Asset'
    _order = 'imported_at desc, name'
    _rec_name = 'name'
    _rec_names_search = ['name', 'ftrack_id', 'asset_type']

    ftrack_id = fields.Char(
        string='FuelTrack ID',
        required=True,
        index=True,
        readonly=True,
        help='Identificador único del producto/asset en FuelTrack',
    )
    name = fields.Char(
        string='Product Name',
        required=True,
        index=True,
    )
    asset_type = fields.Char(
        string='Asset Type',
        index=True,
        help='Tipo de asset (ej: Model, Rig, Texture, etc.)',
    )
    asset_type_short = fields.Char(
        string='Asset Type (Short)',
        help='Código corto del tipo de asset',
    )
    project_id = fields.Many2one(
        'fueltrack.project',
        string='Project',
        index=True,
        ondelete='set null',
    )
    project_name = fields.Char(
        string='Project Name (API)',
        help='Nombre del proyecto tal como viene de la API',
        index=True,
    )
    status = fields.Char(
        string='Status',
        index=True,
    )
    version_count = fields.Integer(
        string='Versions',
        help='Número de versiones disponibles',
    )
    description = fields.Text(
        string='Description',
    )
    parent_name = fields.Char(
        string='Parent Context',
        help='Nombre del contexto padre (Shot, Sequence, etc.)',
    )
    custom_data = fields.Text(
        string='Custom Data (JSON)',
        help='Datos adicionales de la API en formato JSON',
    )

    # Timestamps
    imported_at = fields.Datetime(
        string='Imported At',
        readonly=True,
        index=True,
    )
    import_source = fields.Selection(
        [('cron', 'CRON'), ('manual', 'Manual')],
        string='Source',
        default='manual',
        readonly=True,
        index=True,
    )

    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('ftrack_id_unique', 'unique(ftrack_id)',
         'The FuelTrack ID must be unique.'),
    ]

    # -------------------------------------------------------------------------
    # Display helpers
    # -------------------------------------------------------------------------
    @api.depends('name', 'asset_type')
    def _compute_display_name(self):
        for rec in self:
            name = rec.name or ''
            if rec.asset_type:
                name = f"{name} [{rec.asset_type}]"
            rec.display_name = name

