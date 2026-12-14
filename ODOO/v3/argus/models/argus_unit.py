# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
import requests

class ArgusUnit(models.Model):
    _name = 'argus.unit'
    _description = 'Argus Unit (V_UNIT)'

    unit_id = fields.Integer('UNIT_ID', index=True, required=True, unique=True)
    name = fields.Char('Descripción', required=True)
    type = fields.Selection([('C', 'Currency'), ('M', 'Measure')], string='Tipo', required=True)
    active = fields.Boolean(default=True)
    rep_timestamp = fields.Datetime('REP_TIMESTAMP')

    _sql_constraints = [
        ('unit_id_uniq', 'unique(unit_id)', 'UNIT_ID debe ser único.'),
    ]

class ApiConfig(models.Model):
    _inherit = 'api.config'

    # Asegúrate de que existan estos campos o ajusta los nombres a los tuyos
    usuario = fields.Char('Usuario Argus')      # <— si en tu modelo se llama distinto, usa ese nombre
    clave = fields.Char('Clave Argus')
    auth_token = fields.Char('Auth Token')
    base_url = fields.Char(default='https://www.argusmedia.com/ArgusWSVSTO')

    def _argus_token(self):
        self.ensure_one()
        if not self.auth_token:
            # login GET (puedes cambiarlo a POST si prefieres)
            r = requests.get(
                f"{self.base_url}/api/v1/login",
                params={'username': self.usuario, 'password': self.clave, 'application': 'Odoo-Argus'},
                timeout=60
            )
            r.raise_for_status()
            self.auth_token = r.json().get('AuthToken')
        return self.auth_token

    def action_sync_v_unit(self):
        """Descarga V_UNIT completo y hace upsert a argus.unit"""
        self.ensure_one()
        token = self._argus_token()
        url = f"{self.base_url}/api/v1/lookup/V_UNIT"
        r = requests.get(url, params={'authToken': token}, timeout=180)
        r.raise_for_status()
        data = r.json() or []

        Unit = self.env['argus.unit']
        for item in data:
            # Campos típicos devueltos por V_UNIT: UNIT_ID, DESCRIPTION, TYPE, ACTIVE_YN, REP_TIMESTAMP
            uid = int(item.get('UNIT_ID'))
            vals = {
                'unit_id': uid,
                'name': item.get('DESCRIPTION') or '',
                'type': 'C' if (item.get('TYPE') or '').lower().startswith('curr') else 'M',
                'active': (item.get('ACTIVE_YN') or 'Y') == 'Y',
                'rep_timestamp': item.get('REP_TIMESTAMP'),
            }
            rec = Unit.search([('unit_id', '=', uid)], limit=1)
            if rec:
                rec.write(vals)
            else:
                Unit.create(vals)
        return True
