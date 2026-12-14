# api_config_base/models/argus_metadata_pricetype.py

from odoo import models, fields

class ArgusMetadataPricetype(models.Model):
    _name = 'argus.metadata.pricetype'
    _description = 'Argus Metadata Price Type'

    pricetype_id = fields.Char(required=True, index=True)
    description = fields.Char()
