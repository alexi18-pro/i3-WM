from odoo import models, fields, api

class ArgusCodeCategory(models.Model):
    _name = 'argus.code.category'
    _description = 'Argus Code Category'

    name = fields.Char(string='Name', required=True)
    description = fields.Char(string='Description')
    parent_id = fields.Many2one('argus.code.category', string='Parent Category')
    child_ids = fields.One2many('argus.code.category', 'parent_id', string='Child Categories')

    full_relation = fields.Char(
        string='Full Relation',
        compute='_compute_full_relation',
        store=True
    )

    @api.depends('parent_id', 'name')
    def _compute_full_relation(self):
        for record in self:
            path = record.name or ''
            parent = record.parent_id
            while parent:
                path = f"{parent.name} / {path}"
                parent = parent.parent_id
            record.full_relation = path
