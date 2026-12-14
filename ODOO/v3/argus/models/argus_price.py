# -*- coding: utf-8 -*-
import logging
from datetime import datetime, timedelta
import requests

from odoo import models, fields, api
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

def _base_url(endpoint: str) -> str:
    return (endpoint or '').strip().rstrip('/')

def _parse_dt(s: str):
    try:
        if not s:
            return None
        s2 = s[:-1] if s.endswith('Z') else s
        fmt = "%Y-%m-%dT%H:%M:%S.%f" if '.' in s2 else "%Y-%m-%dT%H:%M:%S"
        return datetime.strptime(s2, fmt)
    except Exception:
        return None

def _cfg_get(config, *names, default=None):
    for n in names:
        if n in config._fields:
            val = getattr(config, n)
            if val:
                return val
    return default

def _cfg_set(config, candidates, value):
    for n in candidates:
        if n in config._fields:
            config.sudo().write({n: value})
            return n
    return None

def _login_argus(endpoint, username, password, application='Odoo-Argus'):
    url = f"{_base_url(endpoint)}/api/v1/login"
    r = requests.get(url, params={'username': username,'password': password,'application': application}, timeout=60)
    r.raise_for_status()
    data = r.json() or {}
    token = data.get('AuthToken')
    if not token:
        raise UserError("Login Argus no devolvió AuthToken.")
    return token


class ArgusPrice(models.Model):
    _name = 'argus.price'
    _description = 'Precios Argus'
    _order = 'publication_date desc, repository_id desc'

    repository_id = fields.Char(string='ID Repositorio', required=True, index=True)
    correction_id = fields.Integer(string='ID Corrección')
    quote_id = fields.Char(string='ID Quote')
    code_id = fields.Char(string='Código Producto', index=True)
    timestamp_id = fields.Integer(string='ID Timestamp')
    continuous_forward = fields.Integer(string='Forward Continuo')
    publication_date = fields.Datetime(string='Fecha Publicación')
    fmt_date = fields.Char(string='Fecha Formateada')
    
    # PRECIO PRINCIPAL (actual - mínimo/apertura)
    value = fields.Float(string='Valor Mínimo', digits=(16, 6))
    
    # NUEVOS CAMPOS - LOS 3 PRECIOS
    value_close = fields.Float(string='Valor Cierre', digits=(16, 6), help='Precio de cierre (PriceTypeId=2)')
    value_mid = fields.Float(string='Valor Medio', digits=(16, 6), help='Precio punto medio (PriceTypeId=8)')
    value_open = fields.Float(string='Valor Apertura', digits=(16, 6), help='Precio de apertura (PriceTypeId=1)')
    
    forward_period = fields.Integer(string='Período Forward')
    forward_year = fields.Integer(string='Año Forward')
    diff_base_roll = fields.Float(string='Roll Base Diferencial')
    pricetype_id = fields.Integer(string='ID Tipo Precio')
    decimal_places = fields.Integer(string='Decimales')
    unit_id1 = fields.Integer(string='ID Unidad 1 (moneda)')
    unit_id2 = fields.Integer(string='ID Unidad 2 (unidad)')
    diff_base_value = fields.Char(string='Valor Base Diferencial')
    diff_base_timing_id = fields.Integer(string='ID Timing Base Diferencial')
    date_modified = fields.Datetime(string='Fecha Modificación')
    correction = fields.Text(string='Corrección')
    error_id = fields.Integer(string='ID Error')
    tag = fields.Integer(string='Etiqueta')
    region = fields.Char(string='Region', index=True)

    is_latest_price = fields.Boolean(
        string='Es último precio', 
        compute='_compute_is_latest_price',
        search='_search_is_latest_price',
        help='Indica si este es el precio más reciente para este producto'
    )

    # CORRECCIÓN: Metadata relationship mejorada
    metadata_id = fields.Many2one(
        'argus.metadata', 
        string='Metadato Argus', 
        compute='_compute_metadata', 
        store=True,
        index=True
    )

    region_id = fields.Many2one(
        'argus.region',
        string='Region',
        compute='_compute_region',
        store=True,
        index=True,
        readonly=True,
    )

    subregion = fields.Char(
        string='Subregion',
        compute='_compute_region',
        store=True,
        index=True,
        readonly=True,
    )

    product_description = fields.Char(
        string='Descripción Producto', 
        related='metadata_id.description', 
        store=True,
        readonly=True
    )

    pa_code = fields.Char(
        string='PA Code',
        compute='_compute_pa_code',
        store=True,
        readonly=True,
        index=True,
        help='Identificador público de Argus Media (ej: PA0012115)'
    )

    # CORRECCIÓN: Campos relacionados directos desde metadata
    unit_from_metadata = fields.Char(
        string='Unidad (Metadata)',
        related='metadata_id.unit',
        store=True,
        readonly=True
    )
    
    delivery_mode_from_metadata = fields.Char(
        string='Modo Entrega (Metadata)',
        related='metadata_id.delivery_mode_name', 
        store=True,
        readonly=True
    )
    
    currency_from_metadata = fields.Char(
        string='Moneda (Metadata)',
        related='metadata_id.currency',
        store=True,
        readonly=True
    )

    delivery_mode_raw = fields.Char(string='Modo Entrega (crudo)')
    delivery_mode_num = fields.Integer(string='DEL_MODE_ID', index=True)
    delivery_mode_id = fields.Many2one('argus.delivery.mode', string='Modo Entrega')
    delivery_mode_name = fields.Char(string='Modo Entrega (nombre)', related='delivery_mode_id.name', store=True)

    # Campos corregidos
    currency_unit_id = fields.Many2one('argus.unit', string='Moneda', compute='_compute_currency_unit', store=True)
    measure_unit_id = fields.Many2one('argus.unit', string='Unidad', compute='_compute_measure_unit', store=True)
    units_display = fields.Char(string='Units', compute='_compute_units_display', store=True)
    currency_id = fields.Many2one('res.currency', string='Currency (Odoo)', compute='_compute_res_currency', store=True)

    imported_at = fields.Datetime(string='Importado en', readonly=True, index=True)
    import_source = fields.Selection([('cron', 'CRON'), ('manual', 'Manual')], string='Origen', default='cron', readonly=True, index=True)

    # ------- Computes CORREGIDOS -------

    @api.depends('code_id')
    def _compute_pa_code(self):
        """PA Code: código Argus en formato completo (7 dígitos, sin prefijo 'PA').

        Ejemplo: code_id='30313' → pa_code='0030313'
        (En el sitio de Argus aparece como PA0030313, aquí mostramos solo el número.)
        """
        for rec in self:
            if rec.code_id:
                try:
                    rec.pa_code = str(int(float(rec.code_id))).zfill(7)
                except (ValueError, TypeError):
                    rec.pa_code = rec.code_id
            else:
                rec.pa_code = False

    @api.depends('code_id', 'date_modified')
    def _compute_is_latest_price(self):
        """Calcula si este registro es el último precio para su código"""
        for record in self:
            record.is_latest_price = False
        
        if self.ids:
            self.env.cr.execute("""
                SELECT id FROM argus_price 
                WHERE id IN %s 
                AND (code_id, date_modified) IN (
                    SELECT code_id, MAX(date_modified) 
                    FROM argus_price 
                    WHERE code_id IS NOT NULL AND date_modified IS NOT NULL
                    GROUP BY code_id
                )
            """, (tuple(self.ids),))
            
            latest_ids = [row[0] for row in self.env.cr.fetchall()]
            for record in self:
                if record.id in latest_ids:
                    record.is_latest_price = True

    def _search_is_latest_price(self, operator, value):
        """Búsqueda para el campo is_latest_price"""
        if operator == '=' and value is True:
            self.env.cr.execute("""
                SELECT id FROM argus_price 
                WHERE (code_id, date_modified) IN (
                    SELECT code_id, MAX(date_modified) 
                    FROM argus_price 
                    WHERE code_id IS NOT NULL AND date_modified IS NOT NULL
                    GROUP BY code_id
                )
            """)
            latest_ids = [row[0] for row in self.env.cr.fetchall()]
            return [('id', 'in', latest_ids)]
        return []

    @api.depends('code_id')
    def _compute_metadata(self):
        """Buscar el producto (argus.metadata) asociado al precio.

        Nota: en la UI a veces el Code ID llega como float (ej. 30315.0). Normalizamos para
        poder hacer match con los code_id guardados como texto/integer en argus.metadata.
        """
        Metadata = self.env['argus.metadata'].sudo()
        for rec in self:
            rec.metadata_id = False
            if not rec.code_id:
                continue

            raw = str(rec.code_id).strip()

            # Candidatos de búsqueda en orden de preferencia
            candidates = []
            if raw:
                candidates.append(raw)

            # Si viene como "30315.0" -> "30315"
            if raw.endswith('.0'):
                candidates.append(raw[:-2])

            # Si viene como float, probar int y formato 1 decimal
            try:
                fval = float(raw)
                candidates.append(str(int(fval)))
                candidates.append(f"{fval:.1f}")
            except Exception:
                pass

            # Quitar duplicados manteniendo orden
            seen = set()
            candidates = [c for c in candidates if c and not (c in seen or seen.add(c))]

            meta = False
            for c in candidates:
                meta = Metadata.search([('code_id', '=', c)], limit=1)
                if meta:
                    break

            rec.metadata_id = meta

    @api.depends('metadata_id', 'code_id')
    def _compute_region(self):
        """Asigna región/subregión desde el catálogo de Regiones.

        La relación se define en argus.region.line:
          - line.product_id (argus.metadata) pertenece a una region_id (argus.region)
        """
        RegionLine = self.env['argus.region.line'].sudo()
        for rec in self:
            rec.region_id = False
            rec.subregion = False

            line = False

            # 1) Match por metadata_id (lo correcto)
            if rec.metadata_id:
                line = RegionLine.search([('product_id', '=', rec.metadata_id.id)], limit=1)

            # 2) Fallback por code_id (por si el metadata_id no se pudo computar por formato)
            if not line and rec.code_id:
                raw = str(rec.code_id).strip()
                candidates = [raw]
                if raw.endswith('.0'):
                    candidates.append(raw[:-2])
                try:
                    fval = float(raw)
                    candidates.append(str(int(fval)))
                except Exception:
                    pass

                # Quitar duplicados manteniendo orden
                seen = set()
                candidates = [c for c in candidates if c and not (c in seen or seen.add(c))]

                for c in candidates:
                    line = RegionLine.search([('code_id', '=', c)], limit=1)
                    if line:
                        break

            if line and line.region_id:
                rec.region_id = line.region_id
                rec.subregion = line.region_id.subregion or False


    @api.depends('metadata_id')
    def _compute_currency_unit(self):
        """CORRECCIÓN: Usar el campo relacionado directo"""
        for rec in self:
            if rec.metadata_id and rec.metadata_id.currency:
                # Buscar en argus.unit por el nombre de la moneda desde metadata
                unit = self.env['argus.unit'].sudo().search([
                    ('name', '=', rec.metadata_id.currency)
                ], limit=1)
                rec.currency_unit_id = unit.id if unit else False
            else:
                rec.currency_unit_id = False

    @api.depends('metadata_id')
    def _compute_measure_unit(self):
        """CORRECCIÓN: Usar el campo relacionado directo"""
        for rec in self:
            if rec.metadata_id and rec.metadata_id.unit:
                # Buscar en argus.unit por el nombre de la unidad desde metadata
                unit = self.env['argus.unit'].sudo().search([
                    ('name', '=', rec.metadata_id.unit)
                ], limit=1)
                rec.measure_unit_id = unit.id if unit else False
            else:
                rec.measure_unit_id = False

    @api.depends('metadata_id', 'metadata_id.units', 'currency_from_metadata', 'unit_from_metadata')
    def _compute_units_display(self):
        for rec in self:
            # Primero intentar el campo 'units' de metadata (formato 'USD/m3')
            if rec.metadata_id and rec.metadata_id.units:
                rec.units_display = rec.metadata_id.units
            else:
                # Fallback: construir desde currency y unit
                cur = rec.currency_from_metadata or ''
                uom = rec.unit_from_metadata or ''
                rec.units_display = f"{cur}/{uom}" if cur and uom else (cur or uom or '')

    @api.depends('currency_unit_id')
    def _compute_res_currency(self):
        Currency = self.env['res.currency'].sudo()
        for rec in self:
            rec.currency_id = Currency.search([('name', '=', rec.currency_unit_id.name)], limit=1).id or False

    # CORRECCIÓN: Método para forzar recálculo de relaciones con metadata
    def update_metadata_relations(self):
        """Método para forzar la actualización de relaciones con metadata"""
        _logger.info("[ARGUS] Forzando actualización de relaciones con metadata")
        self.search([])._compute_metadata()
        return True

    # ------- Importador ACTUALIZADO para funcionar como el wizard -------
    @api.model
    def importar_precios_argus(self):
        """Importador ACTUALIZADO - usa misma lógica que el wizard con agrupación mejorada"""
        _logger.info(">>> [ARGUS] Import Prices iniciando (misma lógica que wizard)…")
        
        ConfigModel = self.env.get('argus.api.config') or self.env['api.config']
        config = ConfigModel.sudo().search([('name', '=', 'argus')], limit=1)
        if not config:
            _logger.error("[ARGUS] Configuración no encontrada")
            return
    
        endpoint = _cfg_get(config, 'endpoint', 'base_url')
        if not endpoint:
            _logger.error("[ARGUS] Endpoint no configurado")
            return
    
        token = self._ensure_token(config)
        if not token:
            _logger.error("[ARGUS] Token no disponible")
            return
    
        # ✅✅✅ COMENTARIO: Usamos el mismo rango de tiempo que el wizard (últimas 4 horas)
        end_dt = datetime.utcnow() - timedelta(minutes=2)
        start_dt = end_dt - timedelta(hours=4)
    
        # ✅✅✅ COMENTARIO: Mantenemos endpoint /updated por compatibilidad
        url = f"{_base_url(endpoint)}/api/v1/price/updated"
        params = {
            'authToken': token,
            'startDate': start_dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
            'endDate': end_dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
            'startId': 0
        }
    
        total = 0
        precios_ignorados = 0
        
        # ✅✅✅ COMENTARIO: Diccionario temporal para agrupar por clave única MEJORADA
        # Incluye ForwardPeriod y ForwardYear como en el wizard
        precios_agrupados = {}
        
        # ✅✅✅ COMENTARIO: Helper para buscar unidades (igual que en wizard)
        def _find_unit(raw_value, is_currency=False):
            """Busca unidad por unit_id (igual que en wizard)"""
            Unit = self.env['argus.unit'].sudo()
            
            if raw_value is None:
                return Unit.browse()
            
            try:
                unit_id = int(raw_value)
            except (ValueError, TypeError):
                return Unit.browse()
            
            # Buscar solo por unit_id ya que external_id no existe en el modelo
            unit = Unit.search([
                ('unit_id', '=', unit_id)
            ], limit=1)
            
            return unit

        while True:
            try:
                r = requests.get(url, params=params, timeout=180)
                if r.status_code == 401:
                    # Re-login si hay error de autenticación
                    username = _cfg_get(config, 'username', 'usuario')
                    password = _cfg_get(config, 'password', 'clave')
                    token = _login_argus(endpoint, username, password)
                    if token:
                        _cfg_set(config, ('token','auth_token'), token)
                        params['authToken'] = token
                        r = requests.get(url, params=params, timeout=180)
                r.raise_for_status()
                payload = r.json() or {}
                prices = payload.get('Prices', []) or []
            except Exception as e:
                _logger.error("[ARGUS] Error en la API: %s", e)
                break
    
            if not prices:
                break
    
            for p in prices:
                # ✅✅✅ COMENTARIO: ACEPTAR LOS 3 TIPOS DE PRECIO PRINCIPALES (igual que wizard)
                pricetype_id = p.get('PricetypeId')
                allowed_pricetypes = [1, 2, 8]  # Mínimo, Máximo, Medio
                
                if pricetype_id not in allowed_pricetypes:
                    _logger.debug("[ARGUS] Ignorando precio con PricetypeId=%s para %s", 
                                pricetype_id, p.get('CodeId'))
                    precios_ignorados += 1
                    continue
                
                price_value = p.get('Value')
                
                if price_value is None:
                    _logger.warning("[ARGUS] Precio nulo para %s, ignorando", p.get('CodeId'))
                    continue
                
                # ✅✅✅ COMENTARIO: Clave única MEJORADA incluye ForwardPeriod y ForwardYear (igual que wizard)
                code_id = p.get('CodeId')
                pub_date = p.get('PublicationDate')
                forward_period = p.get('ForwardPeriod', 0)
                forward_year = p.get('ForwardYear', 0)
                clave = f"{code_id}_{pub_date}_{forward_period}_{forward_year}"
                
                _logger.info("[ARGUS] Precio %s para %s (Contrato %s-%s): %s (PricetypeId=%s)", 
                           "MÍNIMO" if pricetype_id == 1 else "MÁXIMO" if pricetype_id == 2 else "MEDIO",
                           code_id, forward_period, forward_year, price_value, pricetype_id)
    
                # ✅✅✅ COMENTARIO: Agrupar por clave (igual que wizard)
                if clave not in precios_agrupados:
                    u1 = p.get('UnitId1')
                    u2 = p.get('UnitId2')
                    unit1 = _find_unit(u1)
                    unit2 = _find_unit(u2)
                    
                    precios_agrupados[clave] = {
                        'repository_id': p.get('RepositoryId'),
                        'correction_id': p.get('CorrectionId'),
                        'quote_id': p.get('QuoteId'),
                        'code_id': code_id,
                        'timestamp_id': p.get('TimestampId'),
                        'continuous_forward': p.get('ContinuousForward'),
                        'publication_date': _parse_dt(pub_date),
                        'fmt_date': p.get('FmtDate'),
                        'value': None,           # Mínimo (1)
                        'value_close': None,     # MÁXIMO (2)
                        'value_mid': None,       # Medio (8)
                        'value_open': None,      # Apertura (1 - mismo que mínimo)
                        'forward_period': forward_period,
                        'forward_year': forward_year,
                        'diff_base_roll': p.get('DiffBaseRoll'),
                        'pricetype_id': pricetype_id,
                        'decimal_places': p.get('DecimalPlaces'),
                        'unit_id1': u1,
                        'unit_id2': u2,
                        'diff_base_value': p.get('DiffBaseValue'),
                        'diff_base_timing_id': p.get('DiffBaseTimingId'),
                        'date_modified': _parse_dt(p.get('DateModified')),
                        'correction': p.get('Correction'),
                        'error_id': p.get('ErrorId'),
                        'tag': p.get('Tag'),
                        'currency_unit_id': unit1.id or False,
                        'measure_unit_id': unit2.id or False,
                        'imported_at': fields.Datetime.now(),
                        'import_source': 'cron',
                    }
                
                # ✅✅✅ COMENTARIO: Asignación CORREGIDA según Argus (igual que wizard)
                if pricetype_id == 1:  # Mínimo/Apertura
                    precios_agrupados[clave]['value'] = price_value
                    precios_agrupados[clave]['value_open'] = price_value
                elif pricetype_id == 2:  # MÁXIMO
                    precios_agrupados[clave]['value_close'] = price_value
                elif pricetype_id == 8:  # Medio
                    precios_agrupados[clave]['value_mid'] = price_value
    
            # Verificar si hay más páginas
            if (payload.get('Amount') or 0) <= (payload.get('Limit') or 0):
                break
            params['startId'] = prices[-1].get('RepositoryId')
    
        # ✅✅✅ COMENTARIO: Procesar los precios agrupados con búsqueda mejorada (igual que wizard)
        for clave, vals in precios_agrupados.items():
            # Solo crear/actualizar si tenemos al menos un precio
            if vals['value'] is not None or vals['value_close'] is not None or vals['value_mid'] is not None:
                
                # ✅✅✅ COMENTARIO: Buscamos por clave compuesta para evitar duplicados (igual que wizard)
                existing = self.search([
                    ('code_id', '=', vals['code_id']),
                    ('publication_date', '=', vals['publication_date']),
                    ('forward_period', '=', vals['forward_period']),
                    ('forward_year', '=', vals['forward_year'])
                ], limit=1)
                
                if existing:
                    existing.write(vals)
                    _logger.debug("[ARGUS] Actualizado registro existente: %s", clave)
                else:
                    self.create(vals)
                    _logger.debug("[ARGUS] Creado nuevo registro: %s", clave)
                total += 1
    
        _logger.info('[ARGUS] Import finalizado. Registros procesados=%s, Ignorados=%s', total, precios_ignorados)

    def _ensure_token(self, config):
        token = _cfg_get(config, 'token', 'auth_token')
        if token:
            return token
        endpoint = _cfg_get(config, 'endpoint', 'base_url')
        username = _cfg_get(config, 'username', 'usuario')
        password = _cfg_get(config, 'password', 'clave')
        if not (endpoint and username and password):
            _logger.error("[ARGUS] Faltan credenciales")
            return None
        token = _login_argus(endpoint, username, password)
        if token:
            _cfg_set(config, ('token', 'auth_token'), token)
        return token

    def action_recompute_regions(self):
        """
        Botón para recalcular region/subregion en los precios seleccionados.
        Usa match por metadata_id y fallback por code_id (normalizado).
        """
        RegionLine = self.env['argus.region.line'].sudo()

        # 1) Mapa por metadata_id
        metadata_ids = [m for m in self.mapped('metadata_id').ids if m]
        lines_by_product = {}
        if metadata_ids:
            lines = RegionLine.search([('product_id', 'in', metadata_ids)])
            # Si hubiera duplicados, nos quedamos con el primero por product_id
            for ln in lines:
                if ln.product_id and ln.product_id.id not in lines_by_product:
                    lines_by_product[ln.product_id.id] = ln

        # 2) Mapa por code_id (fallback)
        # Normalizamos code: "30315.0" -> "30315"
        def norm_code(val):
            if val is False or val is None:
                return False
            s = str(val).strip()
            if s.endswith('.0'):
                s = s[:-2]
            return s

        codes = []
        code_by_price = {}
        for p in self:
            c = norm_code(getattr(p, 'code_id', False))
            if c:
                code_by_price[p.id] = c
                codes.append(c)
        codes = list(set(codes))

        lines_by_code = {}
        if codes:
            # OJO: esto asume que argus.region.line tiene code_id (store=True recomendado)
            lines = RegionLine.search([('code_id', 'in', codes)])
            for ln in lines:
                if ln.code_id and ln.code_id not in lines_by_code:
                    lines_by_code[ln.code_id] = ln

        # 3) Escribimos valores (write) para asegurar que quede guardado (store)
        for p in self:
            ln = False
            if p.metadata_id and p.metadata_id.id in lines_by_product:
                ln = lines_by_product[p.metadata_id.id]
            if not ln:
                c = code_by_price.get(p.id)
                if c and c in lines_by_code:
                    ln = lines_by_code[c]




            
            vals = {
                'region_id': ln.region_id.id if ln and ln.region_id else False,
                
                'subregion': ln.region_id.subregion if ln and ln.region_id else False,
              #  'subregion': ln.subregion if ln else False,   # ajusta si tu subregion viene del line o de region
            }
            p.sudo().write(vals)

        return True
