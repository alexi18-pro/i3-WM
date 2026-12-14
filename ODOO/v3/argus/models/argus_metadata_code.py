from odoo import models, fields

class ArgusMetadataCode(models.Model):
    _name = 'argus.metadata.code'
    _description = 'Código Metadato Argus'

    name = fields.Char(string='Descripción')
    code_id = fields.Char(string='ID Código', required=True)  # El code_id de Argus es CHAR, para búsqueda
    # Puedes agregar más campos si lo deseas (unidad, modo entrega, etc)
