# models/argus_price_latest.py
from odoo import models, fields, tools

class ArgusPriceLatest(models.Model):
    _name = "argus.price.latest"
    _description = "Argus Price - Último por clave"
    _auto = False

    # Campos básicos iniciales - SIN dedupe_key
    code_id = fields.Char(string='Product Code')
    description = fields.Char(string='Description')
    value = fields.Float(string='Value')
    publication_date = fields.Datetime(string='Publication Date')
    currency = fields.Char(string='Currency')
    unit_text = fields.Char(string='Units')

    def init(self):
        # Vista OPTIMIZADA - más eficiente y evita problemas de DISTINCT ON
        tools.drop_view_if_exists(self._cr, 'argus_price_latest')
        self._cr.execute("""
            CREATE OR REPLACE VIEW argus_price_latest AS
            SELECT 
                ROW_NUMBER() OVER () as id,
                ap.code_id,
                ap.description,
                ap.value,
                ap.publication_date,
                ap.currency,
                ap.unit_text
            FROM argus_price ap
            INNER JOIN (
                -- Subconsulta para encontrar el ID del último registro por code_id y fecha
                SELECT 
                    code_id,
                    DATE(publication_date) as pub_date,
                    MAX(publication_date) as max_pub_datetime
                FROM argus_price 
                WHERE code_id IS NOT NULL 
                AND publication_date IS NOT NULL
                GROUP BY code_id, DATE(publication_date)
            ) latest ON ap.code_id = latest.code_id 
                    AND ap.publication_date = latest.max_pub_datetime
            WHERE ap.code_id IS NOT NULL 
            AND ap.publication_date IS NOT NULL
        """)
