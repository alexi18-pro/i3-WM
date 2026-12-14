# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ArgusProductCategory(models.Model):
    _name = "argus.product.category"
    _description = "Argus - Product Category"
    _order = "sequence, name"

    name = fields.Char(string="Category", required=True, index=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("argus_product_category_name_uniq", "unique(name)", "Category already exists."),
    ]


class ArgusProductSubcategory(models.Model):
    _name = "argus.product.subcategory"
    _description = "Argus - Product Subcategory"
    _order = "category_id, sequence, name"

    name = fields.Char(string="Subcategory", required=True, index=True)
    category_id = fields.Many2one(
        "argus.product.category",
        string="Category",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        (
            "argus_product_subcategory_uniq",
            "unique(category_id, name)",
            "Subcategory already exists in this category.",
        ),
    ]


class ArgusRegion(models.Model):
    _name = "argus.region"
    _description = "Argus - Region"
    _rec_name = "display_name"
    _order = "category_id, subcategory_id, subregion"

    region_master_ids = fields.Many2many(
        "argus.region.master",
        string="Regions",
        required=True,
        index=True,
    )

    subregion = fields.Char(string="Subregion", index=True)

    subcategory_id = fields.Many2one(
        "argus.product.subcategory",
        string="Subcategory",
        required=False,
        ondelete="restrict",
        index=True,
    )

    category_id = fields.Many2one(
        "argus.product.category",
        string="Category",
        required=False,
        ondelete="restrict",
        index=True,
    )

    line_ids = fields.One2many(
        "argus.region.line",
        "region_id",
        string="Products",
        copy=True,
    )

    @api.onchange("subcategory_id")
    def _onchange_subcategory_id_set_category(self):
        for rec in self:
            if rec.subcategory_id and rec.subcategory_id.category_id:
                rec.category_id = rec.subcategory_id.category_id

    @api.onchange("category_id")
    def _onchange_category_id_filter_subcategory(self):
        for rec in self:
            if rec.subcategory_id and rec.category_id and rec.subcategory_id.category_id != rec.category_id:
                rec.subcategory_id = False

    display_name = fields.Char(string="Display Name", compute="_compute_display_name", store=False)

    @api.depends("category_id.name", "subcategory_id.name", "region_master_ids.name", "subregion")
    def _compute_display_name(self):
        for rec in self:
            parts = []
            if rec.category_id and rec.category_id.name:
                parts.append(rec.category_id.name)
            if rec.subcategory_id and rec.subcategory_id.name:
                parts.append(rec.subcategory_id.name)
            if rec.region_master_ids:
                region_names = rec.region_master_ids.mapped("name")
                parts.append(", ".join(region_names))
            if rec.subregion:
                parts.append(rec.subregion)
            rec.display_name = " / ".join(parts) if parts else ""

    def action_synchronize_regions(self):
        for region in self:
            products = region.line_ids.mapped("product_id")
            if not products:
                continue

            prices = self.env["argus.price"].search([
                ("metadata_id", "in", products.ids)
            ])

            for price in prices:
                price._compute_region()

        return True


class ArgusRegionLine(models.Model):
    _name = "argus.region.line"
    _description = "Argus - Product by Region"
    _rec_name = "product_id"
    _order = "region_id, product_id"

    region_id = fields.Many2one(
        "argus.region",
        string="Region",
        required=True,
        ondelete="cascade",
        index=True,
    )
    product_id = fields.Many2one(
        "argus.metadata",
        string="Product (Argus Metadata)",
        required=True,
        index=True,
    )

    code_id = fields.Char(string="Code ID", related="product_id.code_id", store=True, readonly=True)
    description = fields.Char(string="Description", related="product_id.description", store=True, readonly=True)

    _sql_constraints = [
        ("argus_region_line_unique", "unique(region_id, product_id)", "This product is already in this region."),
    ]
