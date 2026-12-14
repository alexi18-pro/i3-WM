# -*- coding: utf-8 -*-
from odoo import models, fields, _
from odoo.exceptions import UserError

class FueltrackSyncWizard(models.TransientModel):
    _name = 'fueltrack.sync.wizard'
    _description = 'Manual Sync Wizard for FuelTrack'

    config_id = fields.Many2one(
        'fueltrack.config',
        string='Configuration',
        required=True,
        default=lambda self: self.env['fueltrack.config'].search([('active', '=', True)], limit=1),
    )

    def action_sync_now(self):
        self.ensure_one()
        if not self.config_id:
            raise UserError(_("No active configuration selected."))
            
        return self.config_id.with_context(sync_source='wizard').action_sync_now()
