# -*- coding: utf-8 -*-
import logging
import ast
import requests
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ApiConfig(models.Model):
    _name = 'ecogreen.api_config'
    _description = 'Ecogreen API Config'
    _rec_name = 'name'

    # Identificación
    name = fields.Char(string="Nombre", required=True, default="Ecogreen")

    # Endpoint Ecogreen
    endpoint = fields.Char(
        string="Endpoint", required=True,
        default="https://myecogreenmonitor.com/services/vendorpull/"
    )

    # Credenciales Ecogreen (YA NO obligatorias para poder guardar)
    customer_name = fields.Char(string="Customer Name")   # <- sin required=True
    vendor_name   = fields.Char(string="Vendor Name")     # <- sin required=True
    api_key       = fields.Char(string="API Key")         # <- sin required=True

    # Opcionales
    threshold       = fields.Integer(string="Threshold (%)")
    threshold_email = fields.Char(string="Threshold Email")

    # Auxiliares
    last_tested = fields.Datetime(string="Última Prueba", readonly=True)
    debug_http  = fields.Boolean(string="Debug HTTP", help="Registrar request/response para diagnóstico")

    # Legacy (no usados; se conservan por compatibilidad con código previo)
    user     = fields.Char(string="Usuario")
    password = fields.Char(string="Contraseña")
    token    = fields.Char(string="Token", readonly=True)

    # ----------------- Helpers -----------------
    def _payload(self):
        self.ensure_one()
        payload = {
            "customer_name": (self.customer_name or "").strip(),
            "vendor_name":   (self.vendor_name or "").strip(),
            "api_key":       (self.api_key or "").strip(),
        }
        if self.threshold not in (None, 0):
            payload["threshold"] = int(self.threshold)
        if (self.threshold_email or "").strip():
            payload["threshold_email"] = self.threshold_email.strip()
        return payload

    def _parse_response(self, resp):
        """Intenta JSON; si no, intenta literal_eval; si no, devuelve texto bruto."""
        try:
            return resp.json()
        except Exception:
            try:
                return ast.literal_eval(resp.text)
            except Exception:
                return {"raw": resp.text}

    def _norm_dt(self, val):
        """Convierte 'YYYY-MM-DDTHH:MM:SS[.ffffff]' a 'YYYY-MM-DD HH:MM:SS' (formato Odoo)."""
        if not val:
            return False
        if isinstance(val, str):
            s = val.replace('T', ' ')
            if '.' in s:
                s = s.split('.', 1)[0]
            return s
        return val

    def _do_request(self):
        """Primero intenta JSON; si el server rechaza, reintenta como FORM."""
        self.ensure_one()
        url = (self.endpoint or "").strip()
        if not url:
            raise UserError(_("Configura el endpoint de Ecogreen."))

        p = self._payload()
        # VALIDACIÓN AQUÍ (al usar), no al guardar
        if not p["customer_name"] or not p["vendor_name"] or not p["api_key"]:
            raise UserError(_("customer_name, vendor_name y api_key son obligatorios (Ecogreen)."))

        headers = {'Accept': 'application/json', 'Content-Type': 'application/json'}

        # 1) JSON
        try:
            r = requests.post(url, json=p, headers=headers, timeout=45)
            if self.debug_http:
                _logger.info("Ecogreen JSON req -> %s payload=%s", url, p)
                _logger.info("Ecogreen JSON resp <- %s %s", r.status_code, r.text[:2000])
        except Exception as e:
            raise UserError(_("No fue posible conectar a Ecogreen (JSON): %s") % e)

        if 200 <= r.status_code < 300:
            data = self._parse_response(r)
            if isinstance(data, dict) and data.get("Message"):
                # Mensajes de negocio del backend (Invalid API Key / Vendor / Pair)
                raise UserError(_("Ecogreen respondió error: %s") % data["Message"])
            return data

        # 2) FORM (por si el servidor realmente espera form-encoded)
        if r.status_code in (400, 401, 403, 404, 415, 500):
            try:
                r2 = requests.post(url, data=p, timeout=45)
                if self.debug_http:
                    _logger.info("Ecogreen FORM req -> %s data=%s", url, p)
                    _logger.info("Ecogreen FORM resp <- %s %s", r2.status_code, r2.text[:2000])
            except Exception as e:
                raise UserError(_("No fue posible conectar a Ecogreen (FORM): %s") % e)

            if not (200 <= r2.status_code < 300):
                raise UserError(_("Ecogreen vendorpull falló (FORM %s): %s") % (r2.status_code, r2.text))

            data = self._parse_response(r2)
            if isinstance(data, dict) and data.get("Message"):
                raise UserError(_("Ecogreen respondió error: %s") % data["Message"])
            return data

        # Ninguno funcionó
        raise UserError(_("Ecogreen vendorpull falló (%s): %s") % (r.status_code, r.text))

    # ----------------- Botones -----------------
    def action_test_connection(self):
        for rec in self:
            data = rec._do_request()
            tanks = (data or {}).get("TankList") or []
            rec.last_tested = fields.Datetime.now()
            msg = _("Conexión OK. Tanques recibidos: %s") % len(tanks)
            _logger.info("Ecogreen Test OK: %s", msg)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _("Ecogreen"), 'message': msg, 'sticky': False, 'type': 'success'},
        }

    def action_sync_vendorpull(self):
        Tank = self.env['ecogreen.tank'].sudo()
        Reading = self.env['ecogreen.tank.reading'].sudo()

        created = updated = readings = 0
        for rec in self:
            data = rec._do_request()
            tanklist = (data or {}).get("TankList") or []

            for t in tanklist:
                # Campos de la API (nombres según doc)
                esn = t.get("ESN")
                vals_tank = {
                    "name": t.get("TankID") or esn or "Tank",
                    "esn": esn or "",
                    "product": t.get("product") or "",
                    "latitude": t.get("latitude") or 0.0,
                    "longitude": t.get("longitude") or 0.0,
                    "capacity": t.get("Capacity") or 0.0,
                    "qty_in_tank": t.get("QuantityInTank") or 0.0,
                    "percent_full": t.get("PercentFull") or 0.0,
                    "reading_inches": t.get("ReadingInches") or 0.0,
                    "avg_daily_usage": t.get("avg_daily_usage") or 0.0,
                    "battery": t.get("battery") or 0.0,
                    "last_drop_percent": t.get("last_drop_percent") or 0.0,
                    "days_to_empty": t.get("days_to_empty") or 0.0,
                    # Normaliza fechas ISO 8601 -> formato Odoo
                    "reading_date": rec._norm_dt(t.get("ReadingDate")),
                    "imported_date": rec._norm_dt(t.get("ImportedDate")),
                }
                tank = Tank.search([('esn', '=', esn)], limit=1)
                if tank:
                    tank.write(vals_tank)
                    updated += 1
                else:
                    tank = Tank.create(vals_tank)
                    created += 1

                # Guardar lectura (histórico)
                Reading.create({
                    "tank_id": tank.id,
                    "esn": esn or "",
                    "tank_name": t.get("TankID") or "",
                    "quantity_in_tank": t.get("QuantityInTank") or 0.0,
                    "capacity": t.get("Capacity") or 0.0,
                    "percent_full": t.get("PercentFull") or 0.0,
                    "reading_inches": t.get("ReadingInches") or 0.0,
                    "reading_date": rec._norm_dt(t.get("ReadingDate")),
                    "imported_date": rec._norm_dt(t.get("ImportedDate")),
                    "product": t.get("product") or "",
                    "latitude": t.get("latitude") or 0.0,
                    "longitude": t.get("longitude") or 0.0,
                    "avg_daily_usage": t.get("avg_daily_usage") or 0.0,
                    "battery": t.get("battery") or 0.0,
                    "last_drop_percent": t.get("last_drop_percent") or 0.0,
                    "days_to_empty": t.get("days_to_empty") or 0.0,
                })
                readings += 1

        msg = _("Sync OK. Tanks created: %s, updated: %s, readings saved: %s") % (created, updated, readings)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _("Ecogreen"), 'message': msg, 'sticky': False, 'type': 'success'},
        }
