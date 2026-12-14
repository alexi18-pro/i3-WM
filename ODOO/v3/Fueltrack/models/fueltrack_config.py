# -*- coding: utf-8 -*-
import csv
import io
import json
import logging
import threading
from datetime import datetime

import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from .fueltrack_price import normalize_category

_logger = logging.getLogger(__name__)

# Lock global para prevenir ejecuciones simultáneas
_sync_lock = threading.Lock()


class FueltrackConfig(models.Model):
    _name = "fueltrack.config"
    _description = "FuelTrack API Configuration"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string="Connection Name",
        required=True,
        default="fueltrack",
        tracking=True,
    )
    server_url = fields.Char(
        string="Server URL",
        required=True,
        help="URL del servidor FuelTrack Pro (ej: http://72.61.70.134:8001)",
        tracking=True,
    )
    api_user = fields.Char(
        string="API User",
        help="Usuario o email para la autenticación API (opcional)",
        tracking=True,
    )
    api_key = fields.Char(
        string="API Key",
        required=True,
        help="Clave API de FuelTrack (ej: ftrack_live_xxxxx)",
    )
    last_sync = fields.Datetime(
        string="Last Sync",
        readonly=True,
        tracking=True,
    )
    last_sync_status = fields.Selection(
        [('success', 'Success'), ('error', 'Error'), ('partial', 'Partial')],
        string="Last Sync Status",
        readonly=True,
        tracking=True,
    )
    last_sync_message = fields.Text(
        string="Last Sync Details",
        readonly=True,
    )
    sync_in_progress = fields.Boolean(
        string="Sync In Progress",
        default=False,
        readonly=True,
        help="Flag para evitar ejecuciones simultáneas",
    )
    sync_frequency = fields.Selection(
        [
            ('15', 'Every 15 Minutes'),
            ('30', 'Every 30 Minutes'),
            ('60', 'Every Hour'),
            ('120', 'Every 2 Hours'),
            ('360', 'Every 6 Hours'),
            ('720', 'Every 12 Hours'),
            ('1440', 'Every 24 Hours'),
        ],
        string="Sync Frequency",
        default='60',
        help="Frecuencia del CRON de sincronización automática",
    )
    active = fields.Boolean(default=True)

    # -------------------------------------------------------------------------
    # API Helpers
    # -------------------------------------------------------------------------
    def _get_base_url(self):
        """Normaliza la URL base del servidor."""
        url = (self.server_url or '').strip().rstrip('/')
        # Remover /admin.html u otras rutas del frontend
        for suffix in ('/admin.html', '/admin', '/index.html'):
            if url.endswith(suffix):
                url = url[:len(url) - len(suffix)]
        return url.rstrip('/')

    def _get_headers(self):
        """Headers para la API REST de FuelTrack Pro."""
        headers = {
            'Accept': 'application/json',
            'X-API-KEY': self.api_key or '',
        }
        return headers

    def _api_get(self, endpoint, timeout=180):
        """
        Realiza una petición GET a la API REST de FuelTrack Pro.

        Args:
            endpoint: Path relativo (ej: '/api/v1/public/prices')
            timeout: Timeout en segundos.

        Returns:
            dict con la respuesta JSON de la API.
        """
        base_url = self._get_base_url()
        if not base_url:
            raise UserError(_("Server URL no configurada."))

        url = f"{base_url}{endpoint}"
        headers = self._get_headers()

        _logger.info("[FUELTRACK] GET → %s", url)

        try:
            resp = requests.get(
                url,
                headers=headers,
                timeout=timeout,
                allow_redirects=True,
            )
        except requests.exceptions.ConnectionError as e:
            raise UserError(
                _("No se pudo conectar a la API de FuelTrack en %s. "
                  "Verifica la URL del servidor.") % url
            ) from e
        except requests.exceptions.Timeout as e:
            raise UserError(
                _("La API de FuelTrack no respondió a tiempo (%ss).") % timeout
            ) from e
        except Exception as e:
            raise UserError(
                _("Error conectando a FuelTrack: %s") % str(e)
            ) from e

        # Validar respuesta
        ctype = (resp.headers.get('Content-Type') or '').lower()
        if resp.status_code == 401:
            raise UserError(
                _("API Key inválida o no autorizada. Verifica tus credenciales.")
            )
        if resp.status_code == 403:
            raise UserError(
                _("Acceso denegado. La API Key no tiene permisos suficientes.")
            )
        if resp.status_code == 404:
            raise UserError(
                _("Endpoint no encontrado: %s. Verifica la URL del servidor.") % url
            )
        if resp.status_code != 200:
            raise UserError(
                _("La API devolvió un error (HTTP %s).") % resp.status_code
            )
        if 'application/json' not in ctype:
            raise UserError(
                _("La API no devolvió JSON (content-type: %s). "
                  "Verifica que la URL apunte a un servidor FuelTrack Pro.") % ctype
            )

        return resp.json()

    # -------------------------------------------------------------------------
    # Sync Core — Método único compartido por CRON y botón
    # -------------------------------------------------------------------------
    def _sync_data(self):
        """
        Método único de sincronización. Llamado tanto por el CRON como por el botón manual.

        Flujo:
        1. Verifica que no haya sync en curso (lock).
        2. Sincroniza precios de commodities.
        3. Sincroniza noticias/reportes EIA.
        4. Registra log con resultados.
        5. Actualiza last_sync.
        """
        self.ensure_one()

        # Prevenir ejecuciones simultáneas
        if not _sync_lock.acquire(blocking=False):
            msg = "Sincronización ya en curso. Espere a que termine."
            _logger.warning("[FUELTRACK] %s", msg)
            raise UserError(_(msg))

        try:
            # Marcar como en progreso
            self.sudo().write({'sync_in_progress': True})
            self.env.cr.commit()

            errors = []
            results = {}

            # --- Sync Precios ---
            try:
                price_created, price_updated = self._sync_prices()
                results['prices'] = {
                    'created': price_created,
                    'updated': price_updated,
                }
                _logger.info(
                    "[FUELTRACK] Prices sync: %s created, %s updated",
                    price_created, price_updated,
                )
            except Exception as e:
                errors.append(f"Prices: {e}")
                _logger.error("[FUELTRACK] Error syncing prices: %s", e)

            # --- Sync Noticias ---
            try:
                news_created, news_updated = self._sync_news()
                results['news'] = {
                    'created': news_created,
                    'updated': news_updated,
                }
                _logger.info(
                    "[FUELTRACK] News sync: %s created, %s updated",
                    news_created, news_updated,
                )
            except Exception as e:
                errors.append(f"News: {e}")
                _logger.error("[FUELTRACK] Error syncing news: %s", e)

            # --- Sync EIA History (JSON) ---
            try:
                eia_created, eia_updated = self._sync_eia_history()
                results['eia_history'] = {
                    'created': eia_created,
                    'updated': eia_updated,
                }
                _logger.info(
                    "[FUELTRACK] EIA History sync: %s created, %s updated",
                    eia_created, eia_updated,
                )
            except Exception as e:
                errors.append(f"EIA History: {e}")
                _logger.error("[FUELTRACK] Error syncing EIA History: %s", e)

            # --- Sync CSVs (EIA, OilPrice, FRED) ---
            for csv_method, res_key, name in [
                ('_sync_eia_csv', 'eia_csv', 'EIA CSV'),
                ('_sync_oilprice_csv', 'oilprice_csv', 'OilPrice CSV'),
                ('_sync_fred_csv', 'fred_csv', 'FRED CSV'),
            ]:
                try:
                    c, u = getattr(self, csv_method)()
                    results[res_key] = {'created': c, 'updated': u}
                    _logger.info("[FUELTRACK] %s sync: %s created, %s updated", name, c, u)
                except Exception as e:
                    errors.append(f"{name}: {e}")
                    _logger.error("[FUELTRACK] Error syncing %s: %s", name, e)

            # --- Sync OTC ---
            try:
                otc_created, otc_updated = self._sync_otc()
                results['otc'] = {
                    'created': otc_created,
                    'updated': otc_updated,
                }
                _logger.info(
                    "[FUELTRACK] OTC sync: %s created, %s updated",
                    otc_created, otc_updated,
                )
            except Exception as e:
                errors.append(f"OTC: {e}")
                _logger.error("[FUELTRACK] Error syncing OTC: %s", e)

            # --- Sync OilPrice ---
            try:
                oil_created, oil_updated = self._sync_oilprice()
                results['oilprice'] = {
                    'created': oil_created,
                    'updated': oil_updated,
                }
                _logger.info(
                    "[FUELTRACK] OilPrice sync: %s created, %s updated",
                    oil_created, oil_updated,
                )
            except Exception as e:
                errors.append(f"OilPrice: {e}")
                _logger.error("[FUELTRACK] Error syncing OilPrice: %s", e)

            # --- Sync FRED History ---
            try:
                fred_created, fred_updated = self._sync_fred_history()
                results['fred_history'] = {
                    'created': fred_created,
                    'updated': fred_updated,
                }
                _logger.info(
                    "[FUELTRACK] FRED History sync: %s created, %s updated",
                    fred_created, fred_updated,
                )
            except Exception as e:
                errors.append(f"FRED History: {e}")
                _logger.error("[FUELTRACK] Error syncing FRED History: %s", e)

            # --- Sync DTN Rack Prices ---
            try:
                dtn_created, dtn_updated = self._sync_dtn_rack_prices()
                results['dtn'] = {
                    'created': dtn_created,
                    'updated': dtn_updated,
                }
                _logger.info(
                    "[FUELTRACK] DTN Rack Prices sync: %s created, %s updated",
                    dtn_created, dtn_updated,
                )
            except Exception as e:
                errors.append(f"DTN Rack Prices: {e}")
                _logger.error("[FUELTRACK] Error syncing DTN Rack Prices: %s", e)

            # --- Determinar estado ---
            if not errors:
                status = 'success'
                msg_parts = []
                for key, vals in results.items():
                    msg_parts.append(
                        f"{key.title()}: {vals['created']} new, {vals['updated']} updated"
                    )
                message = " | ".join(msg_parts) or "No data to sync."
            elif results:
                status = 'partial'
                msg_parts = []
                for key, vals in results.items():
                    msg_parts.append(
                        f"{key.title()}: {vals['created']} new, {vals['updated']} updated"
                    )
                message = " | ".join(msg_parts) + " || Errors: " + "; ".join(errors)
            else:
                status = 'error'
                message = "Errors: " + "; ".join(errors)

            # --- Guardar resultado ---
            now = fields.Datetime.now()
            self.sudo().write({
                'last_sync': now,
                'last_sync_status': status,
                'last_sync_message': message,
                'sync_in_progress': False,
            })

            # --- Crear log ---
            self.env['fueltrack.sync.log'].sudo().create({
                'config_id': self.id,
                'sync_date': now,
                'status': status,
                'message': message,
                'details': json.dumps(results, indent=2, default=str),
                'errors': "\n".join(errors) if errors else False,
                'source': self.env.context.get('sync_source', 'manual'),
            })

            return status, message

        except Exception as e:
            # Error general no controlado
            self.sudo().write({
                'last_sync': fields.Datetime.now(),
                'last_sync_status': 'error',
                'last_sync_message': str(e),
                'sync_in_progress': False,
            })
            self.env['fueltrack.sync.log'].sudo().create({
                'config_id': self.id,
                'sync_date': fields.Datetime.now(),
                'status': 'error',
                'message': str(e),
                'source': self.env.context.get('sync_source', 'manual'),
            })
            raise
        finally:
            # Siempre liberar el lock y limpiar flag
            try:
                self.sudo().write({'sync_in_progress': False})
            except Exception:
                pass
            _sync_lock.release()

    # -------------------------------------------------------------------------
    # Sync: Prices
    # -------------------------------------------------------------------------
    def _sync_prices(self):
        """
        Sincroniza precios desde /api/v1/public/prices.
        Crea productos al vuelo si el ticker no existe.
        Usa normalize_category para tolerar cualquier categoría desconocida.
        """
        Price = self.env['fueltrack.price'].sudo()
        created = updated = 0

        result = self._api_get('/api/v1/public/prices')

        if not result.get('success'):
            raise UserError(_("La API de precios retornó un error."))

        data = result.get('data', [])
        if not isinstance(data, list):
            _logger.warning("[FUELTRACK] Prices: unexpected data format: %s", type(data))
            return 0, 0

        now = fields.Datetime.now()

        for item in data:
            if not isinstance(item, dict):
                continue

            ticker = str(item.get('ticker') or item.get('code') or '').strip()
            if not ticker:
                continue

            # Parsear fecha de actualización
            api_updated = item.get('updated_at')
            if api_updated and isinstance(api_updated, str):
                try:
                    api_updated = datetime.fromisoformat(api_updated)
                except (ValueError, TypeError):
                    api_updated = False

            # Normalizar categoría con fallback seguro
            raw_cat = item.get('category') or item.get('type') or ''
            category = normalize_category(raw_cat)

            direction_raw = item.get('direction', '')
            direction = direction_raw if direction_raw in ('up', 'down', 'flat') else 'flat'

            vals = {
                'ticker': ticker,
                'name': item.get('name', ticker),
                'category': category,
                'subcategory': item.get('subcategory') or item.get('type') or '',
                'price': float(item.get('price') or 0.0),
                'change_pct': float(item.get('change_pct') or 0.0),
                'direction': direction,
                'unit': item.get('unit') or item.get('currency') or '',
                'source': item.get('source') or '',
                'api_updated_at': api_updated or False,
                'last_sync': now,
            }

            try:
                # Buscar incluyendo registros archivados para evitar fallo
                # en la constraint unique(ticker) cuando active=False
                rec = Price.with_context(active_test=False).search(
                    [('ticker', '=', ticker)], limit=1
                )
                if rec:
                    # Reactivar si estaba archivado y actualizar
                    vals['active'] = True
                    rec.write(vals)
                    updated += 1
                else:
                    # Creación al vuelo — nunca se descarta un ticker nuevo
                    Price.create(vals)
                    created += 1
            except Exception as e:
                _logger.error("[FUELTRACK] Error upserting price ticker=%s: %s", ticker, e)
                continue

        return created, updated

    # -------------------------------------------------------------------------
    # Sync: News
    # -------------------------------------------------------------------------
    def _sync_news(self):
        """Sincroniza noticias/reportes desde /api/v1/public/news."""
        News = self.env['fueltrack.news'].sudo()
        created = updated = 0

        result = self._api_get('/api/v1/public/news')

        if not result.get('success'):
            raise UserError(_("La API de noticias retornó un error."))

        data = result.get('data', [])
        if not isinstance(data, list):
            _logger.warning("[FUELTRACK] News: unexpected data format: %s", type(data))
            return 0, 0

        now = fields.Datetime.now()

        for item in data:
            if not isinstance(item, dict):
                continue

            api_id = item.get('id')
            if not api_id:
                continue

            # Parsear timestamp
            timestamp = item.get('timestamp')
            if timestamp and isinstance(timestamp, str):
                try:
                    timestamp = datetime.fromisoformat(timestamp)
                except (ValueError, TypeError):
                    timestamp = False

            vals = {
                'api_id': api_id,
                'title': item.get('title', ''),
                'body': item.get('body', ''),
                'source': item.get('source', ''),
                'timestamp': timestamp or False,
                'last_sync': now,
            }

            try:
                rec = News.search([('api_id', '=', api_id)], limit=1)
                if rec:
                    rec.write(vals)
                    updated += 1
                else:
                    News.create(vals)
                    created += 1
            except Exception as e:
                _logger.error(
                    "[FUELTRACK] Error processing news %s: %s",
                    api_id, e,
                )
                continue

        return created, updated

    # -------------------------------------------------------------------------
    # Sync: EIA History
    # -------------------------------------------------------------------------
    def _sync_eia_history(self):
        """
        Sincroniza el historial de precios EIA.

        ESTRATEGIA DINÁMICA (actualizada 2026-08-29):
        1. Intenta obtener tickers EIA del endpoint principal /api/v1/public/prices
           (filtrando por source='EIA' o ticker que comience con 'EIA-')
        2. Si el endpoint principal no devuelve tickers EIA, usa la lista de fallback
           con los 22 tickers confirmados que responden con datos.
        3. Para cada ticker, consulta /prices/history?ticker=X&source=eia
           y sincroniza el historial completo.

        Esto garantiza que si FuelTrack agrega más tickers EIA a su API,
        Odoo los importará automáticamente en el siguiente sync.
        """
        History = self.env['fueltrack.price.history'].sudo()
        Price = self.env['fueltrack.price'].sudo()
        created = updated = 0
        now = fields.Datetime.now()

        # --- Tickers de fallback (confirmados al 2026-08-29) ---
        # Solo se usan si la API no devuelve tickers EIA en /public/prices
        FALLBACK_EIA_TICKERS = [
            'EIA-RETAIL-EPMR-NUS', 'EIA-RETAIL-EPMR-SCA', 'EIA-RETAIL-EPMR-R10',
            'EIA-RETAIL-EPMR-R20', 'EIA-RETAIL-EPMR-R30', 'EIA-RETAIL-EPMR-R40',
            'EIA-RETAIL-EPMR-R50', 'EIA-RETAIL-EPMP-NUS', 'EIA-RETAIL-EPMP-SCA',
            'EIA-RETAIL-EPMP-R10', 'EIA-RETAIL-EPMP-R20', 'EIA-RETAIL-EPMP-R30',
            'EIA-RETAIL-EPMP-R40', 'EIA-RETAIL-EPMP-R50', 'EIA-RETAIL-EPD2D-NUS',
            'EIA-RETAIL-EPD2D-SCA', 'EIA-RETAIL-EPD2D-R10', 'EIA-RETAIL-EPD2D-R20',
            'EIA-RETAIL-EPD2D-R30', 'EIA-RETAIL-EPD2D-R40', 'EIA-RETAIL-EPD2D-R50',
            'EIA-FUT-HO-M1',
        ]

        # --- 1. Descubrimiento dinámico de tickers EIA ---
        eia_tickers = []
        try:
            prices_result = self._api_get('/api/v1/public/prices')
            if prices_result.get('success'):
                eia_tickers = [
                    item['ticker']
                    for item in prices_result.get('data', [])
                    if isinstance(item, dict)
                    and item.get('ticker')
                    and (
                        item.get('source', '').upper() == 'EIA'
                        or str(item.get('ticker', '')).upper().startswith('EIA-')
                    )
                ]
        except Exception as e:
            _logger.warning(
                "[FUELTRACK] EIA History: no se pudo obtener tickers dinámicos (%s)", e
            )

        # --- 2. Fallback si la API no expone tickers EIA en /public/prices ---
        if not eia_tickers:
            eia_tickers = FALLBACK_EIA_TICKERS
            _logger.info(
                "[FUELTRACK] EIA History: usando fallback con %s tickers conocidos",
                len(eia_tickers),
            )
        else:
            _logger.info(
                "[FUELTRACK] EIA History: %s tickers EIA descubiertos dinámicamente",
                len(eia_tickers),
            )

        # --- 3. Sincronizar historial para cada ticker ---
        for ticker in eia_tickers:
            try:
                result = self._api_get(
                    f'/api/v1/public/prices/history?ticker={ticker}&source=eia'
                )
                if not result.get('success'):
                    continue

                items = result.get('items', [])
                if not items:
                    continue

                latest_item = None

                for item in items:
                    if not isinstance(item, dict):
                        continue

                    # Parsear la fecha
                    pub_date_str = item.get('publication_date')
                    if not pub_date_str:
                        continue
                    
                    try:
                        pub_date = datetime.strptime(pub_date_str, '%Y-%m-%d').date()
                    except (ValueError, TypeError):
                        continue

                    # Track the latest item for the main price model
                    if not latest_item or pub_date_str > latest_item.get('publication_date', ''):
                        latest_item = item

                    hist_vals = {
                        'ticker': ticker,
                        'name': item.get('description', ticker),
                        'date': pub_date,
                        'price': item.get('price_value', 0.0),
                        'price_low': item.get('price_low') or 0.0,
                        'price_high': item.get('price_high') or 0.0,
                        'category': item.get('category', 'Prices'),
                        'source': 'EIA',
                        'active': True,
                        'last_sync': now,
                    }

                    # Parse extracted_at
                    ext_at = item.get('extracted_at')
                    if ext_at:
                        try:
                            # Drop timezone info if present (Odoo expects naive UTC datetime)
                            if ext_at.endswith('Z'):
                                ext_at = ext_at[:-1]
                            vals['extracted_at'] = datetime.fromisoformat(ext_at)
                        except (ValueError, TypeError):
                            pass

                    rec = History.with_context(active_test=False).search(
                        [('ticker', '=', ticker), ('date', '=', pub_date)], limit=1
                    )
                    if rec:
                        rec.write(hist_vals)
                        updated += 1
                    else:
                        History.create(hist_vals)
                        created += 1

                # Actualizar también el modelo principal de precios con el dato más reciente
                if latest_item:
                    price_vals = {
                        'ticker': ticker,
                        'name': latest_item.get('description', ticker),
                        'category': latest_item.get('category', 'Prices'),
                        'price': latest_item.get('price_value', 0.0),
                        'source': 'EIA',
                        'active': True,
                        'last_sync': now,
                    }
                    ext_at = latest_item.get('extracted_at')
                    if ext_at:
                        try:
                            if ext_at.endswith('Z'):
                                ext_at = ext_at[:-1]
                            price_vals['api_updated_at'] = datetime.fromisoformat(ext_at)
                        except (ValueError, TypeError):
                            pass

                    p_rec = Price.with_context(active_test=False).search(
                        [('ticker', '=', ticker)], limit=1
                    )
                    if p_rec:
                        price_vals['active'] = True
                        p_rec.write(price_vals)
                    else:
                        Price.create(price_vals)

            except Exception as e:
                _logger.error("[FUELTRACK] Error processing EIA History for %s: %s", ticker, e)
                continue

        return created, updated

    # -------------------------------------------------------------------------
    # Sync: OTC
    # -------------------------------------------------------------------------
    def _sync_otc(self):
        """
        Sincroniza el catálogo físico OTC desde /api/v1/public/otc/json.

        Estructura real de la API (verificada 2026-08-28):
            {
                "V_CODE":      "10041",          <- ticker
                "Description": "Ethanol anhy...", <- name
                "Price":       null / float,      <- price (puede ser null)
                "UOM":         "USD/m3",          <- unit
                "Currency":    "USD",
                "Market":      "North America",   <- subcategory
                "Delivery":    "cif",
                "Date":        "2026-08-28"
            }

        NOTA: La API OTC no devuelve campo 'category' ni 'type'.
        Se infiere la categoría a partir de la UOM (unidad de medida).
        Items con Price=null se importan con price=0.0 para mantener el catálogo.
        """
        Price = self.env['fueltrack.price'].sudo()
        created = updated = 0

        # Mapa de palabras clave en UOM → categoría FuelTrack
        UOM_CATEGORY_MAP = [
            ('ethanol', 'Biofuel'),
            ('biodiesel', 'Biofuel'),
            ('bbl', 'Crude'),
            ('crude', 'Crude'),
            ('gal', 'Products'),
            ('diesel', 'Products'),
            ('gasoline', 'Gasolinas'),
            ('gasolina', 'Gasolinas'),
            ('gas', 'Natural gas'),
            ('lng', 'Natural gas'),
            ('lpg', 'Natural gas'),
            ('mmbtu', 'Natural gas'),
            ('mwh', 'Electricity'),
            ('kwh', 'Electricity'),
            ('coal', 'Coal'),
            ('t', 'Industrials'),
            ('mt', 'Industrials'),
        ]

        def infer_category_from_uom(uom, description=''):
            """Infiere categoría desde la unidad de medida o descripción."""
            text = (uom + ' ' + description).lower()
            for keyword, cat in UOM_CATEGORY_MAP:
                if keyword in text:
                    return cat
            return 'Products'  # fallback

        try:
            result = self._api_get('/api/v1/public/otc/json')
            if not result.get('success'):
                raise UserError(_("La API OTC retornó un error."))

            data = result.get('data', [])
            now = fields.Datetime.now()
            skipped_no_price = 0

            for item in data:
                if not isinstance(item, dict):
                    continue

                # Ticker: campo V_CODE (estructura real de la API)
                ticker = str(
                    item.get('V_CODE') or item.get('code') or item.get('ticker') or ''
                ).strip()
                if not ticker:
                    continue

                # Nombre: campo Description
                name = str(
                    item.get('Description') or item.get('name') or ticker
                ).strip()

                # Precio: puede ser null → importamos como 0.0
                raw_price = item.get('Price') or item.get('price')
                try:
                    price_val = float(raw_price) if raw_price is not None else 0.0
                except (ValueError, TypeError):
                    price_val = 0.0

                # Unidad: campo UOM
                unit = str(
                    item.get('UOM') or item.get('unit') or item.get('Currency') or 'USD'
                ).strip()

                # Subcategoría: campo Market
                subcategory = str(
                    item.get('Market') or item.get('Delivery') or ''
                ).strip()

                # Categoría: inferida desde UOM + Description (API no la devuelve)
                category = infer_category_from_uom(unit, name)

                vals = {
                    'ticker': ticker,
                    'name': name,
                    'category': category,
                    'subcategory': subcategory,
                    'price': price_val,
                    'unit': unit,
                    'source': 'OTC',
                    'last_sync': now,
                }

                try:
                    rec = Price.with_context(active_test=False).search(
                        [('ticker', '=', ticker)], limit=1
                    )
                    if rec:
                        vals['active'] = True
                        rec.write(vals)
                        updated += 1
                    else:
                        Price.create(vals)
                        created += 1
                except Exception as e:
                    _logger.error(
                        "[FUELTRACK] OTC upsert error ticker=%s: %s", ticker, e
                    )
                    continue

            _logger.info(
                "[FUELTRACK] OTC sync completo: %s created, %s updated",
                created, updated,
            )

        except UserError:
            raise
        except Exception as e:
            _logger.error("[FUELTRACK] Error syncing OTC: %s", e)
            raise UserError(str(e))

        return created, updated

    # -------------------------------------------------------------------------
    # Sync: OilPrice  (JSON /v1/oilprice/latest  +  CSV /export/oilprice-csv)
    # -------------------------------------------------------------------------
    # -------------------------------------------------------------------------
    # Sync: OilPrice  (JSON /api/v1/oilprice/latest)
    # -------------------------------------------------------------------------
    def _sync_oilprice(self):
        """
        Sincroniza precios de OilPriceAPI desde /api/v1/oilprice/latest.

        Estructura real de la API (verificada 2026-08-28):
            {code, name, price, type, currency, date}

        PROBLEMA CONOCIDO: La API devuelve 122 items con solo 55 codes únicos.
        Cada code aparece 2 veces con precios distintos (Regular vs Premium, etc.)
        Por ejemplo: US_CA → $7.038 (gasolina Premium) y $5.588 (gasolina Regular)

        SOLUCIÓN: Se agrupan por code y se crea un ticker compuesto:
            - Primer precio  → ticker = code         (ej: US_CA)
            - Segundo precio → ticker = code + '_2'  (ej: US_CA_2)
            - Tercer precio  → ticker = code + '_3'  (si hubiera más)

        Endpoint CSV (/export/oilprice-csv) devuelve HTML de login — no funciona.
        """
        Price = self.env['fueltrack.price'].sudo()
        created = updated = 0
        now = fields.Datetime.now()

        try:
            result = self._api_get('/api/v1/oilprice/latest')
            data = result.get('data', []) if result.get('success') else []

            if not data:
                _logger.warning(
                    "[FUELTRACK] OilPrice: endpoint devolvió data vacío. Respuesta: %s",
                    {k: v for k, v in result.items() if k != 'data'},
                )
                return 0, 0

            # --- Agrupar items por code para manejar duplicados ---
            from collections import defaultdict
            by_code = defaultdict(list)
            for item in data:
                if isinstance(item, dict) and item.get('code'):
                    by_code[str(item['code']).strip()].append(item)

            for code, items in by_code.items():
                for idx, item in enumerate(items):
                    # Ticker compuesto: code para el primero, code_2 code_3... para los demás
                    ticker = code if idx == 0 else f"{code}_{idx + 1}"

                    raw_cat = item.get('type') or ''
                    category = normalize_category(raw_cat)

                    # Nombre enriquecido si hay múltiples precios para el mismo code
                    base_name = item.get('name', code)
                    name = base_name if len(items) == 1 else f"{base_name} ({idx + 1})"

                    vals = {
                        'ticker': ticker,
                        'name': name,
                        'category': category,
                        'subcategory': raw_cat,
                        'price': float(item.get('price') or 0.0),
                        'unit': item.get('currency', 'USD'),
                        'source': 'OilPrice',
                        'active': True,
                        'last_sync': now,
                    }

                    # Parsear fecha de la API
                    api_date = item.get('date')
                    if api_date:
                        try:
                            from datetime import datetime as _dt
                            vals['api_updated_at'] = _dt.fromisoformat(api_date)
                        except (ValueError, TypeError):
                            pass

                    try:
                        rec = Price.with_context(active_test=False).search(
                            [('ticker', '=', ticker)], limit=1
                        )
                        if rec:
                            rec.write(vals)
                            updated += 1
                        else:
                            Price.create(vals)
                            created += 1
                    except Exception as e:
                        _logger.error(
                            "[FUELTRACK] OilPrice upsert error ticker=%s: %s", ticker, e
                        )
                        continue

            _logger.info(
                "[FUELTRACK] OilPrice sync: %s codes, %s items -> %s created, %s updated",
                len(by_code), len(data), created, updated,
            )

        except Exception as e:
            _logger.error("[FUELTRACK] Error syncing OilPrice JSON: %s", e)

        return created, updated

    # -------------------------------------------------------------------------
    # Sync: FRED History
    # -------------------------------------------------------------------------
    def _sync_fred_history(self):
        """
        Sincroniza historial de precios para los 12 tickers FRED disponibles.
        Los tickers se obtienen dinámicamente desde /api/v1/public/prices (source=FRED)
        y luego se consulta el historial via /api/v1/public/prices/history?ticker=X.

        Esto complementa los datos actuales de FRED que ya vienen en _sync_prices().
        """
        History = self.env['fueltrack.price.history'].sudo()
        Price = self.env['fueltrack.price'].sudo()
        created = updated = 0
        now = fields.Datetime.now()

        try:
            # 1. Obtener todos los tickers FRED del endpoint principal
            result = self._api_get('/api/v1/public/prices')
            if not result.get('success'):
                return 0, 0

            fred_tickers = [
                item['ticker']
                for item in result.get('data', [])
                if isinstance(item, dict) and item.get('source') == 'FRED' and item.get('ticker')
            ]

            if not fred_tickers:
                _logger.warning("[FUELTRACK] FRED History: no se encontraron tickers FRED")
                return 0, 0

            _logger.info("[FUELTRACK] FRED History: consultando %s tickers", len(fred_tickers))

            for ticker in fred_tickers:
                try:
                    hist_result = self._api_get(
                        f'/api/v1/public/prices/history?ticker={ticker}&source=fred'
                    )
                    if not hist_result.get('success'):
                        continue

                    items = hist_result.get('items', [])
                    if not items:
                        continue

                    latest_item = None

                    for item in items:
                        if not isinstance(item, dict):
                            continue

                        pub_date_str = item.get('publication_date')
                        if not pub_date_str:
                            continue
                        try:
                            from datetime import datetime as _dt
                            pub_date = _dt.strptime(pub_date_str, '%Y-%m-%d').date()
                        except (ValueError, TypeError):
                            continue

                        if not latest_item or pub_date_str > latest_item.get('publication_date', ''):
                            latest_item = item

                        hist_vals = {
                            'ticker': ticker,
                            'name': item.get('description', ticker),
                            'date': pub_date,
                            'price': item.get('price_value', 0.0),
                            'price_low': item.get('price_low') or 0.0,
                            'price_high': item.get('price_high') or 0.0,
                            'category': item.get('category', 'Macro'),
                            'source': 'FRED',
                            'active': True,
                            'last_sync': now,
                        }

                        ext_at = item.get('extracted_at')
                        if ext_at:
                            try:
                                from datetime import datetime as _dt
                                if ext_at.endswith('Z'):
                                    ext_at = ext_at[:-1]
                                hist_vals['extracted_at'] = _dt.fromisoformat(ext_at)
                            except (ValueError, TypeError):
                                pass

                        rec = History.with_context(active_test=False).search(
                            [('ticker', '=', ticker), ('date', '=', pub_date)], limit=1
                        )
                        if rec:
                            hist_vals['active'] = True
                            rec.write(hist_vals)
                            updated += 1
                        else:
                            History.create(hist_vals)
                            created += 1

                    # Actualizar precio actual en fueltrack.price con el más reciente
                    if latest_item:
                        price_vals = {
                            'ticker': ticker,
                            'name': latest_item.get('description', ticker),
                            'category': latest_item.get('category', 'Macro'),
                            'price': latest_item.get('price_value', 0.0),
                            'source': 'FRED',
                            'active': True,
                            'last_sync': now,
                        }
                        ext_at = latest_item.get('extracted_at')
                        if ext_at:
                            try:
                                from datetime import datetime as _dt
                                if ext_at.endswith('Z'):
                                    ext_at = ext_at[:-1]
                                price_vals['api_updated_at'] = _dt.fromisoformat(ext_at)
                            except (ValueError, TypeError):
                                pass

                        p_rec = Price.with_context(active_test=False).search(
                            [('ticker', '=', ticker)], limit=1
                        )
                        if p_rec:
                            p_rec.write(price_vals)
                        else:
                            Price.create(price_vals)

                except Exception as e:
                    _logger.error(
                        "[FUELTRACK] FRED History error ticker=%s: %s", ticker, e
                    )
                    continue

        except Exception as e:
            _logger.error("[FUELTRACK] Error en _sync_fred_history: %s", e)

        return created, updated



    # -------------------------------------------------------------------------
    # Sync: CSV Endpoints (EIA, OilPrice, FRED)
    # -------------------------------------------------------------------------
    def _sync_csv_endpoint(self, endpoint, source_name):
        """
        Sincroniza desde los endpoints B2B CSV de FuelTrack.
        Usa estructura estándar: Category, Subcategory, Description, Ticker, Price_USD, Publication_Date
        Solo envía el header X-API-KEY para saltar sesión web.
        """
        History = self.env['fueltrack.price.history'].sudo()
        Price = self.env['fueltrack.price'].sudo()
        created = updated = 0
        now = fields.Datetime.now()

        try:
            base_url = self._get_base_url()
            # Enviar ÚNICAMENTE X-API-KEY, sin cookies ni auth básica
            headers = {'X-API-KEY': self.api_key or ''}
            
            resp = requests.get(
                f"{base_url}{endpoint}",
                headers=headers,
                timeout=180,
            )
            if resp.status_code != 200 or not resp.text.strip():
                _logger.warning("[FUELTRACK] %s CSV: status=%s body_len=%s",
                                source_name, resp.status_code, len(resp.text))
                return 0, 0

            reader = csv.DictReader(io.StringIO(resp.text))
            for row in reader:
                ticker = str(row.get('Ticker') or '').strip()
                if not ticker:
                    continue

                raw_cat = str(row.get('Category') or '').strip()
                category = normalize_category(raw_cat)
                subcategory = str(row.get('Subcategory') or '').strip()
                name = str(row.get('Description') or ticker)

                try:
                    price_val = float(row.get('Price_USD') or 0)
                except ValueError:
                    price_val = 0.0

                pub_date_str = str(row.get('Publication_Date') or '').strip()
                try:
                    pub_date = datetime.strptime(pub_date_str[:10], '%Y-%m-%d').date()
                except (ValueError, TypeError):
                    continue  # Sin fecha válida no garantizamos idempotencia en history

                hist_vals = {
                    'ticker': ticker,
                    'name': name,
                    'date': pub_date,
                    'price': price_val,
                    'category': category,
                    'source': source_name,
                    'active': True,
                    'last_sync': now,
                }

                # UPSERT en history (constraint unique ticker+date)
                try:
                    rec = History.with_context(active_test=False).search(
                        [('ticker', '=', ticker), ('date', '=', pub_date)], limit=1
                    )
                    if rec:
                        rec.write(hist_vals)
                        updated += 1
                    else:
                        History.create(hist_vals)
                        created += 1
                except Exception as e:
                    _logger.error("[FUELTRACK] %s CSV upsert error ticker=%s date=%s: %s",
                                  source_name, ticker, pub_date, e)
                    continue

                # Actualizar precio actual
                price_vals = {
                    'ticker': ticker,
                    'name': name,
                    'category': category,
                    'subcategory': subcategory,
                    'price': price_val,
                    'source': source_name,
                    'active': True,
                    'last_sync': now,
                }
                try:
                    p_rec = Price.with_context(active_test=False).search(
                        [('ticker', '=', ticker)], limit=1
                    )
                    if p_rec:
                        p_rec.write(price_vals)
                    else:
                        Price.create(price_vals)
                except Exception as e:
                    _logger.error("[FUELTRACK] %s CSV price upsert error ticker=%s: %s", source_name, ticker, e)

        except Exception as e:
            _logger.error("[FUELTRACK] Error en CSV sync %s: %s", endpoint, e)

        return created, updated

    def _sync_eia_csv(self):
        return self._sync_csv_endpoint('/api/v1/export/eia-gov-csv', 'EIA')

    def _sync_oilprice_csv(self):
        return self._sync_csv_endpoint('/api/v1/export/oilprice-csv', 'OilPrice')

    def _sync_fred_csv(self):
        return self._sync_csv_endpoint('/api/v1/export/fred-gov-csv', 'FRED')


    # -------------------------------------------------------------------------
    # UI Actions
    # -------------------------------------------------------------------------
    def action_test_connection(self):
        """Botón 'Test Connection' en el formulario."""
        self.ensure_one()
        try:
            result = self._api_get('/api/v1/public/prices')
            count = result.get('count', 0)
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Connection Test"),
                    "message": _(
                        "✅ Connection successful! Found %s commodities."
                    ) % count,
                    "type": "success",
                    "sticky": False,
                },
            }
        except Exception as e:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Connection Test"),
                    "message": _("❌ Connection failed: %s") % str(e),
                    "type": "danger",
                    "sticky": True,
                },
            }

    def action_sync_now(self):
        """Botón 'Sync Now' — llama al mismo método que usa el CRON."""
        self.ensure_one()
        try:
            status, message = self.with_context(sync_source='manual')._sync_data()
            ntype = 'success' if status == 'success' else (
                'warning' if status == 'partial' else 'danger'
            )
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("FuelTrack Sync"),
                    "message": message,
                    "type": ntype,
                    "sticky": status != 'success',
                },
            }
        except UserError:
            raise
        except Exception as e:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("FuelTrack Sync"),
                    "message": _("❌ Error: %s") % str(e),
                    "type": "danger",
                    "sticky": True,
                },
            }

    def action_view_sync_logs(self):
        """Botón para ver historial de sincronizaciones."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sync Logs'),
            'res_model': 'fueltrack.sync.log',
            'view_mode': 'list,form',
            'domain': [('config_id', '=', self.id)],
            'context': {'default_config_id': self.id},
        }

    # -------------------------------------------------------------------------
    # DTN Rack Prices Sync
    # -------------------------------------------------------------------------
    def _sync_dtn_rack_prices(self):
        """
        Sincroniza los precios físicos de DTN Rack Prices desde el CSV.
        """
        base_url = self._get_base_url()
        if not base_url:
            raise UserError(_("Server URL no configurada."))

        url = f"{base_url}/api/v1/export/rack-prices/dtn/csv"
        headers = {
            'X-API-KEY': self.api_key or ''
        }

        _logger.info("[FUELTRACK] Iniciando descarga de CSV DTN: %s", url)

        resp = requests.get(url, headers=headers, timeout=180)
        resp.raise_for_status()
        resp.encoding = 'utf-8-sig'

        rack_model = self.env['fueltrack.rack.price'].sudo()
        records_created = 0
        records_updated = 0

        # Leer CSV en memoria
        csv_data = io.StringIO(resp.text)
        reader = csv.DictReader(csv_data)

        for row in reader:
            terminal_code = row.get('Terminal_Code')
            product_code = row.get('Product_Code')
            effective_date = row.get('Effective_Date')
            price_usd_gal = row.get('Price_USD_Gal')

            if not terminal_code or not product_code or not effective_date or not price_usd_gal:
                continue

            vals = {
                'terminal_name': row.get('Terminal_Name'),
                'state_code': row.get('State'),
                'padd_region': row.get('PADD'),
                'supplier': row.get('Supplier'),
                'price_usd_gal': float(price_usd_gal),
                'extracted_at': fields.Datetime.now(),
            }

            existing_record = rack_model.search([
                ('terminal_code', '=', terminal_code),
                ('product_code', '=', product_code),
                ('effective_date', '=', effective_date),
            ], limit=1)

            if existing_record:
                existing_record.write(vals)
                records_updated += 1
            else:
                vals.update({
                    'terminal_code': terminal_code,
                    'product_code': product_code,
                    'effective_date': effective_date,
                })
                rack_model.create(vals)
                records_created += 1

        return records_created, records_updated

    # -------------------------------------------------------------------------
    # CRON Entry Point
    # -------------------------------------------------------------------------
    @api.model
    def _cron_sync_data(self):
        """
        Punto de entrada del CRON. Busca la configuración activa y ejecuta sync.
        Usa el mismo método _sync_data() que el botón manual.
        """
        configs = self.sudo().search([('active', '=', True)])
        if not configs:
            _logger.warning("[FUELTRACK] CRON: No active FuelTrack config found.")
            return

        for config in configs:
            if config.sync_in_progress:
                _logger.warning(
                    "[FUELTRACK] CRON: Skipping '%s' — sync already in progress.",
                    config.name,
                )
                continue

            try:
                config.with_context(sync_source='cron')._sync_data()
            except Exception as e:
                _logger.error(
                    "[FUELTRACK] CRON: Error syncing '%s': %s",
                    config.name, e,
                )
                # No re-raise: el cron no debe romperse si una config falla
                continue
