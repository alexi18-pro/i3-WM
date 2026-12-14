# -*- coding: utf-8 -*-
import logging
from datetime import datetime, timedelta
import requests

from odoo import models, fields, api

_logger = logging.getLogger(__name__)


def _canon_int(val):
    """Convierte '59.0' -> 59, '59' -> 59, None/'' -> None (tolerante)."""
    try:
        if val in (None, '', False):
            return None
        return int(float(str(val)))
    except Exception:
        return None


def _base_url(endpoint):
    return (endpoint or '').strip().rstrip('/')


class ArgusDeliveryMode(models.Model):
    _name = 'argus.delivery.mode'
    _description = 'Argus Delivery Mode (V_DEL_MODE)'
    _order = 'external_id asc'

    external_id = fields.Integer(string='ID', index=True, required=True)
    name        = fields.Char(string='Nombre', index=True, required=True)
    active      = fields.Boolean(string='Activo', default=True)

    _sql_constraints = [
        ('argus_delmode_unique', 'unique(external_id)', 'Ya existe un Delivery Mode con ese ID.')
    ]

    # ---------------------------------------------------------------------
    # Sincronización con Argus
    # ---------------------------------------------------------------------
    @api.model
    def _get_api_token(self):
        """Obtiene/renueva token desde api.config (primer registro)."""
        Config = self.env['api.config']
        cfg = Config.search([], limit=1)
        if not cfg:
            raise ValueError("No hay un registro en api.config para obtener endpoint/credenciales.")

        base_url = _base_url(getattr(cfg, 'endpoint', '') or getattr(cfg, 'base_url', ''))
        if not base_url:
            raise ValueError("Endpoint no configurado en api.config (endpoint/base_url).")

        token = getattr(cfg, 'token', '') or getattr(cfg, 'auth_token', '')

        if token:
            return base_url, token

        # login si no hay token
        username = (getattr(cfg, 'user', '') or getattr(cfg, 'username', '') or getattr(cfg, 'usuario', '')).strip()
        password = (getattr(cfg, 'password', '') or getattr(cfg, 'clave', '')).strip()
        if not (username and password):
            raise ValueError("Faltan credenciales en api.config (usuario/contraseña).")

        try:
            r = requests.get(
                f"{base_url}/api/v1/login",
                params={'username': username, 'password': password, 'application': 'Odoo-Loader'},
                timeout=180
            )
            r.raise_for_status()
            token = (r.json() or {}).get('AuthToken') or ''
            # intenta guardar en cfg si el campo existe
            try:
                cfg.sudo().write({'token': token})
            except Exception:
                pass
            return base_url, token
        except Exception as e:
            raise ValueError(f"Fallo login Argus: {e}")

    @api.model
    def _parse_rows(self, payload):
        """
        Devuelve una lista de dicts [{'DEL_MODE_ID': .., 'DEL_MODE_NAME': ..}, ...]
        aceptando múltiples formatos: dict con varias claves o lista directa.
        """
        if payload is None:
            return []

        # Si ya es lista, devolverla tal cual (filtrando solo dicts)
        if isinstance(payload, list):
            return [row for row in payload if isinstance(row, dict)]

        # Si es dict, buscar posibles claves contenedor
        if isinstance(payload, dict):
            for key in ('V_DEL_MODE', 'Rows', 'Result', 'Items', 'data', 'rows', 'result'):
                rows = payload.get(key)
                if isinstance(rows, list):
                    return [row for row in rows if isinstance(row, dict)]
            # A veces el diff trae TableDiffs → Inserts/Updates
            if 'TableDiffs' in payload and isinstance(payload['TableDiffs'], list):
                rows = []
                for t in payload['TableDiffs']:
                    if not isinstance(t, dict):
                        continue
                    for k in ('Inserts', 'Updates'):
                        part = t.get(k)
                        if isinstance(part, list):
                            rows.extend([row for row in part if isinstance(row, dict)])
                return rows
            # Si el propio payload ya luce como una fila (dict de una fila), lo envolvemos
            guess_keys = {'DEL_MODE_ID', 'DeliveryModeID', 'DeliveryModeId', 'DEL_MODE_NAME', 'DeliveryModeName', 'Name', 'NAME', 'Description', 'DESCRIPTION'}
            if any(k in payload for k in guess_keys):
                return [payload]
        # cualquier otro formato, vacío
        return []

    @api.model
    def _row_to_vals(self, row):
        """Mapea una fila a (external_id, name) normalizados."""
        dm_id = (_canon_int(row.get('DEL_MODE_ID'))
                 or _canon_int(row.get('DeliveryModeID'))
                 or _canon_int(row.get('DeliveryModeId'))
                 or _canon_int(row.get('ID'))
                 or _canon_int(row.get('Id'))
                 or _canon_int(row.get('id')))
        dm_name = (
            row.get('DEL_MODE_NAME')
            or row.get('DeliveryModeName')
            or row.get('NAME')
            or row.get('Name')
            or row.get('Description')
            or row.get('DESCRIPTION')
            or ''
        )
        name = str(dm_name).strip() if dm_name is not None else ''
        return dm_id, name

    @api.model
    def action_sync_from_argus(self):
        """
        Intenta:
          1) /api/v1/lookup/V_DEL_MODE/diff (30 días)
          2) fallback /api/v1/lookup/V_DEL_MODE (full)
        y hace upsert en argus.delivery.mode.
        """
        base_url, token = self._get_api_token()

        created = updated = 0
        got_any = False

        # --------- 1) DIFF ----------
        try:
            changes_from = (datetime.utcnow() - timedelta(days=30)).strftime('%Y-%m-%d')
            url = f"{base_url}/api/v1/lookup/V_DEL_MODE/diff"
            params = {'authToken': token, 'changesFrom': changes_from}
            r = requests.get(url, params=params, timeout=240)
            if r.status_code == 401:
                # re-login rápido
                base_url, token = self._get_api_token()
                params['authToken'] = token
                r = requests.get(url, params=params, timeout=240)
            r.raise_for_status()

            rows = self._parse_rows(r.json())
            for row in rows:
                dm_id, name = self._row_to_vals(row)
                if dm_id is None or not name:
                    continue
                rec = self.search([('external_id', '=', dm_id)], limit=1)
                vals = {'name': name, 'active': True}
                if rec:
                    rec.write(vals)
                    updated += 1
                else:
                    vals['external_id'] = dm_id
                    self.create(vals)
                    created += 1
            got_any = bool(rows)
        except Exception as e:
            _logger.warning("[ARGUS] V_DEL_MODE diff falló (continuo con fallback): %s", e)

        # --------- 2) FULL (fallback) ----------
        if not got_any:
            try:
                url = f"{base_url}/api/v1/lookup/V_DEL_MODE"
                params = {'authToken': token}
                r = requests.get(url, params=params, timeout=240)
                if r.status_code == 401:
                    base_url, token = self._get_api_token()
                    params['authToken'] = token
                    r = requests.get(url, params=params, timeout=240)
                r.raise_for_status()

                payload = r.json()
                rows = self._parse_rows(payload)

                for row in rows:
                    dm_id, name = self._row_to_vals(row)
                    if dm_id is None or not name:
                        continue
                    rec = self.search([('external_id', '=', dm_id)], limit=1)
                    vals = {'name': name, 'active': True}
                    if rec:
                        rec.write(vals)
                        updated += 1
                    else:
                        vals['external_id'] = dm_id
                        self.create(vals)
                        created += 1
            except Exception as e:
                _logger.error("[ARGUS] Fallback V_DEL_MODE completo falló: %s", e)

        _logger.info("[ARGUS] Delivery Modes sincronizados. creados=%s, actualizados=%s", created, updated)

        # Notificación en UI
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Argus',
                'message': f'Delivery Modes sincronizados (nuevos: {created}, actualizados: {updated}).',
                'sticky': False,
            }
        }
