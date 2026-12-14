from odoo import models, fields, api
import requests
import logging

_logger = logging.getLogger(__name__)

class ArgusTestPrice(models.Model):
    _name = "argustest.price"
    _description = "Argus Test Prices"

    name = fields.Char("Name")
    value = fields.Float("Value")
    date = fields.Date("Date")

    @api.model
    def fetch_prices_from_argus(self):
        api_url = "https://www.argusmedia.com/ArgusWSVSTO/api/v1"
        username = "<REDACTED>"
        password = "<REDACTED>"

        try:
            login_url = f"{api_url}/login"
            credentials = {"username": username, "password": password}
            login_response = requests.post(login_url, json=credentials, timeout=10)

            _logger.info("Login response: %s", login_response.text)

            if login_response.status_code != 200:
                _logger.error("Failed to login: %s", login_response.text)
                return

            token = login_response.json().get("authToken") or login_response.json().get("AuthToken")
            if not token:
                _logger.error("No token received from Argus API.")
                return

            _logger.info("Received token: %s", token)

            prices_url = f"{api_url}/prices"
            headers = {"Authorization": f"Bearer {token}"}
            prices_response = requests.get(prices_url, headers=headers, timeout=10)

            _logger.info("Prices response: %s", prices_response.text)

            if prices_response.status_code != 200:
                _logger.error("Failed to fetch prices: %s", prices_response.text)
                return

            data = prices_response.json()
            for item in data:
                self.create({
                    "name": item.get("name", "N/A"),
                    "value": item.get("value", 0.0),
                    "date": item.get("date")
                })

            _logger.info("Prices successfully fetched and saved.")
        except Exception as e:
            _logger.exception("Exception while fetching prices: %s", str(e))
