# api_config_base/models/argus_metadata_deliverymode.py

from odoo import models, fields

class ArgusMetadataDeliveryMode(models.Model):
    _name = 'argus.metadata.deliverymode'
    _description = 'Argus Metadata Delivery Mode'

    delivery_mode_id = fields.Char(required=True, index=True)
    description = fields.Char()
