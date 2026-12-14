# -*- coding: utf-8 -*-
from odoo import models, fields

class ArgusRegionMaster(models.Model):
    _name = "argus.region.master"
    _description = "Argus - Region Master"
    _order = "name"

    name = fields.Char(string="Region Name", required=True)

    _sql_constraints = [
        ("name_uniq", "unique(name)", "Region name must be unique"),
    ]
