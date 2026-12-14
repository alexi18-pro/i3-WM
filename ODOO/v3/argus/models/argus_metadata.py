# -*- coding: utf-8 -*-
import logging
import requests

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ArgusMetadata(models.Model):
    _name = 'argus.metadata'
    _description = 'Argus Metadata (V_CODE)'
    _order = 'code_id'


    # Campo usado como nombre para mostrar en many2one
    _rec_name = 'description'
    # Identificadores y descripciones
    code_id = fields.Char(string='ID Código', index=True, required=True)
    description = fields.Char(string='Descripción')
    quote_id = fields.Char(string='Quote ID')
    repository_id = fields.Char(string='Repository ID')

    # Unidades / moneda
    currency = fields.Char(string='Moneda')
    unit = fields.Char(string='Unidad')
    units = fields.Char(string='Units')
    unit1 = fields.Char(string='Unidad 1')
    unit2 = fields.Char(string='Unidad 2')

    # Delivery (como texto para evitar fallos de conversión 15.0 -> int)
    delivery_mode_id = fields.Char(string='DEL_MODE_ID')
    delivery_mode_name = fields.Char(string='Modo Entrega')

    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('argus_metadata_code_unique', 'unique(code_id)', 'El ID de código debe ser único.'),
    ]

    # -----------------------------
    # Helpers
    # -----------------------------
    @api.model
    def _base_url(self, endpoint: str) -> str:
        ep = (endpoint or '').strip()
        if not ep:
            return ''
        try:
            return self.env['api.config']._normalize_base(ep).rstrip('/')
        except Exception:
            ep = ep.rstrip('/')
            if '/api/v1' in ep:
                ep = ep.split('/api/v1', 1)[0]
            return ep.rstrip('/')

    @staticmethod
    def _pick(d, *keys):
        for k in keys:
            if k in d:
                return d.get(k)
        low = {str(k).lower(): v for k, v in d.items()}
        for k in keys:
            v = low.get(str(k).lower())
            if v is not None:
                return v
        return None

    @api.model
    def _ensure_token(self, cfg):
        token = getattr(cfg, 'token', None)
        if token:
            return token
        if hasattr(cfg, '_login_if_needed'):
            cfg._login_if_needed()
            token = getattr(cfg, 'token', None)
        if not token:
            raise UserError(_('No hay token de autenticación configurado.'))
        return token

    # -----------------------------
    @api.model  
    def sync_from_api(self, cfg):
        """Sincroniza V_CODE desde Argus y devuelve (created, updated)."""
        if not cfg or getattr(cfg, '_name', '') != 'api.config':
            raise UserError(_('Parámetro inválido: se esperaba api.config.'))
    
        token = self._ensure_token(cfg)
        base = self._base_url(getattr(cfg, 'endpoint', ''))
        if not base:
            raise UserError(_('Endpoint/base URL inválido en configuración.'))
    
        url = f"{base}/api/v1/lookup/V_CODE"
        params = {'authToken': token}
        _logger.info('[ARGUS][metadata] GET %s', url)
    
        try:
            resp = requests.get(url, params=params, timeout=60)
            resp.raise_for_status()
        except Exception as e:
            raise UserError(_('No fue posible consultar V_CODE: %s') % e)
    
        try:
            payload = resp.json()
        except Exception:
            preview = (resp.text or '')[:200].replace('\n', ' ')
            raise UserError(_('Respuesta no-JSON de Argus (inicio): %s') % preview)
    
        data = payload.get('data') if isinstance(payload, dict) else payload
        if not isinstance(data, list):
            raise UserError(_('Formato inesperado de V_CODE: se esperaba lista.'))
    
        # ✅✅✅ NUEVO: LOG DETALLADO DE LO QUE LLEGA
        _logger.info('[ARGUS][metadata] ✅ Recibidos %s registros de metadatos', len(data))
        
        # Mostrar los primeros 3 registros completos para diagnóstico
        for i, item in enumerate(data[:3]):
            _logger.info('[ARGUS][metadata] 🔍 Registro %s completo: %s', i, item)
    
        # ✅ OBTENER DICCIONARIO DE UNIDADES PARA CONVERSIÓN
        units_mapping = self._get_units_mapping(cfg)
        delivery_modes_mapping = self._get_delivery_modes_mapping(cfg)
    
        created = updated = 0
        for item in data:
            if not isinstance(item, dict):
                continue
    
            # ✅ CORRECCIÓN: Usar los nombres correctos de la API según documentación
            code_id = str(self._pick(item, 'CodeId', 'code_id') or '')
            unit_id1 = self._pick(item, 'UnitId1', 'UNIT_ID1', 'Unit_Id1')
            unit_id2 = self._pick(item, 'UnitId2', 'UNIT_ID2', 'Unit_Id2')
            del_mode_id = self._pick(item, 'DelModeId', 'DEL_MODE_ID', 'Del_Mode_Id')
    
            # ✅ CONVERTIR IDs A NOMBRES
            currency_name = units_mapping.get(str(unit_id1), '') if unit_id1 else ''
            unit_name = units_mapping.get(str(unit_id2), '') if unit_id2 else ''
            delivery_mode_name = delivery_modes_mapping.get(str(del_mode_id), '') if del_mode_id else ''
    
            # ✅ LOG para verificar la conversión
            if code_id and (unit_id1 or unit_id2):
                _logger.info('[ARGUS][metadata] 📥 Conversión: CodeId=%s, UnitId1=%s->%s, UnitId2=%s->%s, DelModeId=%s->%s', 
                            code_id, unit_id1, currency_name, unit_id2, unit_name, del_mode_id, delivery_mode_name)
    
            # ✅ CALCULAR UNITS como 'moneda/unidad' (ej: USD/m3)
            units_combined = ''
            if currency_name and unit_name:
                units_combined = f"{currency_name}/{unit_name}"
            elif currency_name:
                units_combined = currency_name
            elif unit_name:
                units_combined = unit_name

            # ✅ CALCULAR quote_id (PA Code numérico 7 dígitos) desde code_id
            # V_CODE no devuelve QuoteId, lo derivamos del code_id
            pa_code_num = ''
            if code_id:
                try:
                    pa_code_num = str(int(float(code_id))).zfill(7)
                except (ValueError, TypeError):
                    pa_code_num = code_id

            vals = {
                'code_id': code_id,
                'description': self._pick(item, 'Description', 'DESCRIPTION', 'description'),
                'quote_id': pa_code_num,
                'repository_id': self._pick(item, 'RepositoryId', 'REPOSITORY_ID', 'repository_id'),
                # ✅ GUARDAR NOMBRES EN LUGAR DE IDs
                'currency': currency_name,
                'unit': unit_name,
                'units': units_combined,
                'unit1': str(unit_id1) if unit_id1 else '',
                'unit2': str(unit_id2) if unit_id2 else '',
                'delivery_mode_id': str(del_mode_id) if del_mode_id else '',
                'delivery_mode_name': delivery_mode_name,
                'active': True,
            }
    
            if not code_id:
                continue
    
            rec = self.search([('code_id', '=', code_id)], limit=1)
            if rec:
                clean = {k: v for k, v in vals.items() if v not in (None, '', False)}
                if clean:
                    rec.write(clean)
                    updated += 1
                    _logger.info('[ARGUS][metadata] ✏️ Actualizado: %s', code_id)
            else:
                self.create(vals)
                created += 1
                _logger.info('[ARGUS][metadata] ✅ Creado: %s', code_id)
    
        _logger.info('[ARGUS][metadata] 🎯 Sincronización completada: creados=%s, actualizados=%s', created, updated)
        return created, updated
    
    def _get_units_mapping(self, cfg):
        """Obtiene el mapeo de UNIT_ID a nombres desde V_UNIT"""
        token = self._ensure_token(cfg)
        base = self._base_url(getattr(cfg, 'endpoint', ''))
        
        units_mapping = {}
        try:
            url = f"{base}/api/v1/lookup/V_UNIT"
            params = {'authToken': token}
            _logger.info('[ARGUS][metadata] Obteniendo unidades desde: %s', url)
            
            resp = requests.get(url, params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            
            data = payload.get('data') if isinstance(payload, dict) else payload
            if isinstance(data, list):
                for unit_item in data:
                    unit_id = self._pick(unit_item, 'UnitId', 'UNIT_ID', 'Unit_Id')
                    unit_name = self._pick(unit_item, 'Description', 'DESCRIPTION', 'description')
                    if unit_id and unit_name:
                        units_mapping[str(unit_id)] = unit_name
                
                _logger.info('[ARGUS][metadata] ✅ Obtenidas %s unidades', len(units_mapping))
            else:
                _logger.warning('[ARGUS][metadata] Formato inesperado en V_UNIT')
                
        except Exception as e:
            _logger.error('[ARGUS][metadata] Error obteniendo unidades: %s', e)
        
        return units_mapping
    
    def _get_delivery_modes_mapping(self, cfg):
        """Obtiene el mapeo de DEL_MODE_ID a nombres desde V_DEL_MODE"""
        token = self._ensure_token(cfg)
        base = self._base_url(getattr(cfg, 'endpoint', ''))
        
        delivery_modes_mapping = {}
        try:
            url = f"{base}/api/v1/lookup/V_DEL_MODE"
            params = {'authToken': token}
            _logger.info('[ARGUS][metadata] Obteniendo modos de entrega desde: %s', url)
            
            resp = requests.get(url, params=params, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            
            data = payload.get('data') if isinstance(payload, dict) else payload
            if isinstance(data, list):
                for del_mode_item in data:
                    del_mode_id = self._pick(del_mode_item, 'DelModeId', 'DEL_MODE_ID', 'Del_Mode_Id')
                    del_mode_name = self._pick(del_mode_item, 'Description', 'DESCRIPTION', 'description')
                    if del_mode_id and del_mode_name:
                        delivery_modes_mapping[str(del_mode_id)] = del_mode_name
                
                _logger.info('[ARGUS][metadata] ✅ Obtenidos %s modos de entrega', len(delivery_modes_mapping))
            else:
                _logger.warning('[ARGUS][metadata] Formato inesperado en V_DEL_MODE')
                
        except Exception as e:
            _logger.error('[ARGUS][metadata] Error obteniendo modos de entrega: %s', e)
        
        return delivery_modes_mapping

    # -------------------------------------------------------------------------
    # Display / Search helpers
    # -------------------------------------------------------------------------
    def name_get(self):
        """Mostrar la descripción (y el código) en campos many2one."""
        res = []
        for rec in self:
            desc = (rec.description or '').strip()
            code = (rec.code_id or '').strip()
            if desc and code:
                name = f"{desc} [{code}]"
            else:
                name = desc or code or str(rec.id)
            res.append((rec.id, name))
        return res

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Permite buscar por descripción o por código en campos many2one."""
        args = args or []
        if name:
            domain = ['|', ('description', operator, name), ('code_id', operator, name)]
            recs = self.search(args + domain, limit=limit)
            return recs.name_get()
        return super().name_search(name=name, args=args, operator=operator, limit=limit)
