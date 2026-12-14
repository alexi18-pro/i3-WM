# -*- coding: utf-8 -*-
import logging
import ast
import requests
from odoo import api, models, fields, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

TIMEOUT = 45


class EcogreenClientMixin(models.AbstractModel):
    _name = 'ecogreen.client.mixin'
    _description = 'Ecogreen Client Mixin'

    def _eg_get_config(self):
        ICP = self.env['ir.config_parameter'].sudo()
        return {
            'base_url': (ICP.get_param('ecogreen.base_url') or 'https://myecogreenmonitor.com').strip().rstrip('/'),
            'customer_name': ICP.get_param('ecogreen.customer_name') or '',
            'vendor_name': ICP.get_param('ecogreen.vendor_name') or '',
            'api_key': ICP.get_param('ecogreen.api_key') or '',
            'threshold': ICP.get_param('ecogreen.threshold') or '',
            'threshold_email': ICP.get_param('ecogreen.threshold_email') or '',
        }

    def _eg_headers(self, extra=None):
        h = {'Accept': 'application/json', 'Content-Type': 'application/json'}
        if extra:
            h.update(extra)
        return h

    def eg_vendorpull(self, *, customer_name=None, vendor_name=None, api_key=None,
                      threshold=None, threshold_email=None, as_form=False):
        cfg = self._eg_get_config()
        url = f"{cfg['base_url']}/services/vendorpull/"
        payload = {
            "customer_name": customer_name or cfg['customer_name'],
            "vendor_name":  vendor_name  or cfg['vendor_name'],
            "api_key":      api_key      or cfg['api_key'],
        }
        if threshold not in (None, '', False):
            payload["threshold"] = int(threshold)
        elif cfg['threshold'] not in (None, '', False):
            try:
                payload["threshold"] = int(cfg['threshold'])
            except Exception:
                pass
        if threshold_email or cfg['threshold_email']:
            payload["threshold_email"] = threshold_email or cfg['threshold_email']

        if not payload["customer_name"] or not payload["vendor_name"] or not payload["api_key"]:
            raise UserError(_("Ecogreen: customer_name, vendor_name y api_key son obligatorios."))

        try:
            if as_form:
                resp = requests.post(url, data=payload, timeout=TIMEOUT)
            else:
                resp = requests.post(url, json=payload, headers=self._eg_headers(), timeout=TIMEOUT)
        except Exception as e:
            raise UserError(_("No fue posible conectar a Ecogreen: %s") % e)

        if not (200 <= resp.status_code < 300):
            raise UserError(_("Ecogreen vendorpull falló (%s): %s") % (resp.status_code, resp.text))

        try:
            data = resp.json()
        except Exception:
            try:
                data = ast.literal_eval(resp.text)
            except Exception:
                data = {"raw": resp.text}

        if isinstance(data, dict) and data.get("Message"):
            raise UserError(_("Ecogreen respondió error: %s") % data["Message"])

        return data

    def eg_import_tanklist(self, tanklist):
        _logger.info("Ecogreen: importando %s tanks", len(tanklist or []))
        return len(tanklist or [])

    def action_sync_vendorpull(self):
        data = self.eg_vendorpull()
        tanklist = (data or {}).get('TankList') or []
        count = self.eg_import_tanklist(tanklist)
        msg = _("Ecogreen sincronizado. Tanques recibidos: %s") % count
        _logger.info(msg)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _("Ecogreen"), 'message': msg, 'sticky': False, 'type': 'success'},
        }
