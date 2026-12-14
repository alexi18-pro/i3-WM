# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ArgusPriceExtend(models.Model):
    _inherit = 'argus.price'

    # Descripción del producto (desde argus.metadata), no almacena ni altera BD
    product_description = fields.Char(
        string='Descripción',
        compute='_compute_product_description',
        store=False,
    )

    # Nombre legible del Delivery Mode (desde argus.delivery.mode), no almacena
    delivery_mode_label = fields.Char(
        string='Modo Entrega',
        compute='_compute_delivery_mode_label',
        store=False,
    )

    def _compute_product_description(self):
        """Resuelve descripción juntando por code_id contra argus.metadata."""
        Meta = self.env['argus.metadata']
        code_ids = {rec.code_id for rec in self if rec.code_id}
        desc_by_code = {}
        if code_ids:
            metas = Meta.search([('code_id', 'in', list(code_ids))])
            desc_by_code = {m.code_id: (m.description or '') for m in metas}
        for rec in self:
            rec.product_description = desc_by_code.get(rec.code_id, False) if rec.code_id else False

    def _compute_delivery_mode_label(self):
        """Mapea el ID numérico de delivery mode al nombre en argus.delivery.mode."""
        Delivery = self.env['argus.delivery.mode']

        # Reunir todos los IDs crudos posibles (según cómo venga en tu modelo)
        needed_ids = set()
        for rec in self:
            raw = (
                getattr(rec, 'delivery_mode_num', None) or
                getattr(rec, 'delivery_mode_id', None) or
                getattr(rec, 'delivery_mode', None) or
                getattr(rec, 'delivery_mode_ref', None)
            )
            if raw not in (None, False, ''):
                try:
                    if isinstance(raw, str):
                        raw = float(raw)
                    needed_ids.add(int(raw))
                except Exception:
                    pass

        names_by_id = {}
        if needed_ids:
            dm = Delivery.search([('external_id', 'in', list(needed_ids))])
            names_by_id = {r.external_id: (r.name or '') for r in dm}

        for rec in self:
            name = False
            raw = (
                getattr(rec, 'delivery_mode_num', None) or
                getattr(rec, 'delivery_mode_id', None) or
                getattr(rec, 'delivery_mode', None) or
                getattr(rec, 'delivery_mode_ref', None)
            )
            try:
                if raw not in (None, False, ''):
                    if isinstance(raw, str):
                        raw = float(raw)
                    name = names_by_id.get(int(raw)) or False
            except Exception:
                name = False
            rec.delivery_mode_label = name
