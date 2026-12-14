from odoo import models, fields, api
import requests
import logging

_logger = logging.getLogger(__name__)

class ArgusPrice(models.Model):
    _name = 'argustest.price'
    _description = 'Argus Price'

    name = fields.Char(string="Code")
    value = fields.Float(string="Price")
    date = fields.Date(string="Date")
    description = fields.Text(string="Description")

    @api.model
    def fetch_prices(self):
        url = "https://www.argusmedia.com/ArgusWSVSTO/api/v1/login"
        payload = {
            "username": "<REDACTED>",
            "password": "<REDACTED>"
        }
        try:
            login = requests.post(url, json=payload, timeout=10)
            if login.status_code == 200:
                token = login.json().get("authToken")
                _logger.info("Token recibido: %s", token)
                headers = {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json"
                }
                price_req = requests.post(
                    "https://www.argusmedia.com/ArgusWSVSTO/api/v1/price/updated",
                    headers=headers,
                    json={"LastModified": "2024-01-01T00:00:00Z"},
                    timeout=20
                )
                if price_req.status_code == 200:
                    prices = price_req.json().get("Prices", [])
                    _logger.info("Precios recibidos: %s", prices)
                    for item in prices:
                        self.create({
                            "name": item.get("CodeId"),
                            "value": item.get("PriceValue"),
                            "date": item.get("PriceDate"),
                            "description": item.get("QuoteName")
                        })
                else:
                    _logger.error("Error al traer precios: %s", price_req.text)
            else:
                _logger.error("Error de login: %s", login.text)
        except Exception as e:
            _logger.error("Fallo conexión o proceso: %s", str(e))