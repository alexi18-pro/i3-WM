# api_config_base/models/argus_metadata_diffbase.py

from odoo import models, fields

class ArgusMetadataDiffbase(models.Model):
    _name = 'argus.metadata.diffbase'
    _description = 'Argus Metadata Diff Base'

    value = fields.Char(index=True)
    timing_id = fields.Integer()
    roll = fields.Integer()
    description = fields.Char()
