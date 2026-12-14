# api_config_base/models/argus_metadata_category.py

from odoo import models, fields

class ArgusMetadataCategory(models.Model):
    _name = 'argus.metadata.category'
    _description = 'Argus Metadata Category'

    category_id = fields.Char(required=True, index=True)
    description = fields.Char()
