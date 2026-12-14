# api_config_base/models/argus_metadata_quote.py

from odoo import models, fields

class ArgusMetadataQuote(models.Model):
    _name = 'argus.metadata.quote'
    _description = 'Argus Metadata Quote'

    quote_id = fields.Char(required=True, index=True)
    description = fields.Char()
