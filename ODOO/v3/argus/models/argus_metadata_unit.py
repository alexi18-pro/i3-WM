# api_config_base/models/argus_metadata_unit.py

from odoo import models, fields

class ArgusMetadataUnit(models.Model):
    _name = 'argus.metadata.unit'
    _description = 'Argus Metadata Unit'

    unit_id = fields.Char(required=True, index=True)
    description = fields.Char()
