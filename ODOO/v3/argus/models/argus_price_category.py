from odoo import models, fields, api

class ArgusPriceCategory(models.Model):
    _name = 'argus.price.category'
    _description = 'Categoría de Precios Argus'
    _rec_name = 'description'
    _order = 'parent_path'
    _parent_store = True

    # CAMBIAR: category_id debería ser el id estándar, no un Char
    name = fields.Char(string='ID Categoría', required=True, index=True)
    description = fields.Char(string='Descripción', required=True)
    
    parent_id = fields.Many2one(
        'argus.price.category', 
        string='Categoría Padre', 
        index=True, 
        ondelete='cascade'
    )
    child_ids = fields.One2many(
        'argus.price.category', 
        'parent_id', 
        string='Subcategorías'
    )
    parent_path = fields.Char(index=True)
    active = fields.Boolean(string='Activo', default=True)
    
    # AGREGAR: Campo para la ruta completa
    full_path = fields.Char(
        string='Ruta Completa',
        compute='_compute_full_path',
        store=True
    )
    
    rep_timestamp = fields.Datetime(string='Última Actualización')
    start_date = fields.Date(string='Fecha Inicio')
    end_date = fields.Date(string='Fecha Fin')
    
    @api.depends('parent_id', 'description')
    def _compute_full_path(self):
        for category in self:
            if category.parent_id:
                category.full_path = f"{category.parent_id.full_path} / {category.description}"
            else:
                category.full_path = category.description
