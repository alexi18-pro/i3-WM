# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class FueltrackProject(models.Model):
    _name = 'fueltrack.project'
    _description = 'FuelTrack Project'
    _order = 'name'
    _rec_name = 'name'
    _rec_names_search = ['name', 'ftrack_id']

    ftrack_id = fields.Char(
        string='FuelTrack ID',
        required=True,
        index=True,
        readonly=True,
        help='Identificador único del proyecto en FuelTrack',
    )
    name = fields.Char(
        string='Project Name',
        required=True,
        index=True,
    )
    full_name = fields.Char(
        string='Full Name',
        help='Nombre completo del proyecto incluyendo ruta',
    )
    status = fields.Char(
        string='Status',
        index=True,
    )
    start_date = fields.Datetime(
        string='Start Date',
    )
    end_date = fields.Datetime(
        string='End Date',
    )
    description = fields.Text(
        string='Description',
    )
    active = fields.Boolean(
        default=True,
    )

    # Relación inversa con productos
    product_ids = fields.One2many(
        'fueltrack.product',
        'project_id',
        string='Products',
    )
    product_count = fields.Integer(
        string='# Products',
        compute='_compute_product_count',
    )

    _sql_constraints = [
        ('ftrack_id_unique', 'unique(ftrack_id)',
         'The FuelTrack ID must be unique.'),
    ]

    @api.depends('product_ids')
    def _compute_product_count(self):
        for rec in self:
            rec.product_count = len(rec.product_ids)

    # -------------------------------------------------------------------------
    # Display helpers
    # -------------------------------------------------------------------------
    @api.depends('name', 'status')
    def _compute_display_name(self):
        for rec in self:
            name = rec.name or ''
            if rec.status:
                name = f"{name} [{rec.status}]"
            rec.display_name = name

