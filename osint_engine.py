"""
OSINT ENGINE — Motor de Inteligencia Epidemiológica
Extrae datos REALES de APIs públicas, cruza fuentes y construye perfiles geográficos.
"""
import requests
import pandas as pd
import re
import json
import hashlib
import time
from urllib.parse import quote_plus
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

UA = "EpiSeek-OSINT/2.0 (epidemiological-research)"
TIMEOUT = 12

CUIT_ONLINE_BASE = "https://www.cuitonline.com"

CUIT_ONLINE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    "Referer": f"{CUIT_ONLINE_BASE}/",
    "Upgrade-Insecure-Requests": "1",
}


# ═══════════════════════════════════════════════════════════════════════════════
# BÚSQUEDA EN CUITONLINE.COM
# ═══════════════════════════════════════════════════════════════════════════════
#
# Desde 2025/2026 CuitOnline ofusca el texto visible (nombre, dirección, CUIT)
# para bloquear scrapers: las etiquetas <h2>, <span>, etc. muestran letras
# mezcladas. PERO deja intactos tres lugares que sí son confiables:
#
#   1) <title>            -> "NOMBRE (20-12345678-9), C.A.B.A. - Cuit Online"
#   2) <h1>               -> nombre real
#   3) <meta description> -> "NOMBRE · CUIT: ... · Persona Física · ..."
#
# Además la búsqueda por DNI/CUIT ya no expone href="/detalle/..." en el HTML,
# pero el CUIT sí aparece legible en <span class="cuit">. Con ese CUIT se puede
# entrar directo a https://www.cuitonline.com/detalle/<cuit sin guiones>.
# ═══════════════════════════════════════════════════════════════════════════════

def _resp_text(response) -> str:
    """Devuelve el HTML respetando UTF-8 (CuitOnline no siempre lo declara)."""
    enc = (response.encoding or "").lower()
    if enc in ("", "iso-8859-1", "latin-1"):
        response.encoding = "utf-8"
    return response.text


def _clean_html(text: str) -> str:
    """Quita etiquetas y normaliza espacios."""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _fmt_cuit(digits: str) -> str:
    digits = re.sub(r"\D", "", digits or "")
    if len(digits) == 11:
        return f"{digits[:2]}-{digits[2:10]}-{digits[10]}"
    return ""


def _meta_content(html: str, name: str) -> str:
    """Lee <meta name="..."> en cualquier orden de atributos."""
    patterns = [
        rf'<meta\s+name=["\']{name}["\']\s+content=["\']([^"\']*)["\']',
        rf'<meta\s+content=["\']([^"\']*)["\']\s+name=["\']{name}["\']',
    ]
    for pat in patterns:
        m = re.search(pat, html, re.I | re.S)
        if m:
            return _clean_html(m.group(1))
    return ""


def _titulo_limpio(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    return _clean_html(m.group(1)) if m else ""


def _h1_limpio(html: str) -> str:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    return _clean_html(m.group(1)) if m else ""


def _provincia_legible(valor: str) -> str:
    """Normaliza abreviaturas que usa CuitOnline en el <title>."""
    if not valor:
        return ""
    v = valor.strip().rstrip(".")
    mapa = {
        "C.A.B.A": "Ciudad Autónoma de Buenos Aires",
        "CABA": "Ciudad Autónoma de Buenos Aires",
        "Pcia. Bs. As": "Buenos Aires",
        "Bs. As": "Buenos Aires",
    }
    return mapa.get(v, valor.strip())


def _parsear_detalle(html: str, url: str, tipo_hint: str = "") -> dict:
    """
    Extrae identidad de una página /detalle/ de CuitOnline usando SOLO las
    fuentes que el sitio no ofusca: title, h1 y meta description.
    """
    titulo = _titulo_limpio(html)
    h1 = _h1_limpio(html)
    meta = _meta_content(html, "description")

    cuit = ""
    m = re.search(r"\((\d{2}-\d{8}-\d)\)", titulo)
    if m:
        cuit = m.group(1)
    if not cuit:
        m = re.search(r"CUIT[:\s]*(\d{2}-?\d{8}-?\d)", meta, re.I)
        if m:
            cuit = _fmt_cuit(m.group(1))
    if not cuit:
        m = re.search(r"/detalle/(\d{11})", url)
        if m:
            cuit = _fmt_cuit(m.group(1))

    # Nombre: meta description es la fuente más confiable.
    nombre = ""
    if meta:
        if "(CUIT" in meta.upper():
            nombre = meta.split("(CUIT")[0].strip()
        elif "·" in meta:
            nombre = meta.split("·")[0].strip()
        elif ":" in meta:
            nombre = meta.split(":")[0].strip()
    if not nombre:
        nombre = h1
    if not nombre and titulo:
        nombre = titulo.split("(")[0].strip()

    tipo = tipo_hint
    if not tipo:
        if re.search(r"Persona\s+Jur[ií]dica", meta, re.I):
            tipo = "Persona Jurídica"
        elif re.search(r"Persona\s+F[ií]sica", meta, re.I):
            tipo = "Persona Física"

    # La meta description de personas jurídicas trae:
    #   NOMBRE · CUIT: ... · Persona Jurídica · direccion · Localidad: X
    direccion = localidad = provincia = ""
    if "·" in meta:
        partes = [p.strip() for p in meta.split("·")]
        for i, parte in enumerate(partes):
            low = parte.lower()
            if low.startswith("localidad:"):
                localidad = parte.split(":", 1)[1].strip()
            elif low.startswith("provincia:"):
                provincia = parte.split(":", 1)[1].strip()
            elif low.startswith("direcci"):
                direccion = parte.split(":", 1)[1].strip()
            elif low.startswith("nacionalidad:"):
                pass
            elif (
                i > 2
                and not low.startswith("cuit")
                and "persona" not in low
                and not localidad
                and not direccion
                and len(parte) > 4
            ):
                # segmento de dirección sin etiqueta
                direccion = parte

    # Si el título trae la provincia abreviada ("..., C.A.B.A. - Cuit Online")
    if not provincia and titulo:
        m = re.search(r"\),\s*([^\-]+?)\s*-\s*Cuit Online", titulo, re.I)
        if m:
            provincia = m.group(1).strip()
    provincia = _provincia_legible(provincia)

    return {
        "Nombre": nombre,
        "CUIT": cuit,
        "Tipo": tipo or "Persona Física",
        "Genero": "",
        "URL": url,
        "Detalles": {
            "Direccion": direccion,
            "Localidad": localidad,
            "Provincia": provincia,
            "Nacionalidad": "",
            "Actividad": "",
            "Actividades": [],
            "Impuestos": "",
            "Impuestos_Activos": [],
            "Empleador": "",
            "Fecha_Inscripcion": "",
        },
    }


def _cuits_de_busqueda(html: str) -> list:
    """
    Extrae CUITs legibles del listado de resultados y su tipo de persona.
    Devuelve [(cuit, tipo), ...] sin duplicados y en orden de aparición.
    """
    encontrados = []
    vistos = set()

    # Partimos el HTML por cada resultado
    bloques = re.split(r'<div\s+class=["\']hit["\']', html, flags=re.I)
    for bloque in bloques[1:]:
        m = re.search(r'<span\s+class=["\']cuit["\']>\s*([\d\-]{11,14})\s*</span>', bloque, re.I)
        if not m:
            continue
        cuit = _fmt_cuit(m.group(1))
        if not cuit or cuit in vistos:
            continue
        vistos.add(cuit)
        if re.search(r"Persona\s+Jur[ií]dica", bloque, re.I):
            tipo = "Persona Jurídica"
        elif re.search(r"Persona\s+F[ií]sica", bloque, re.I):
            tipo = "Persona Física"
        else:
            tipo = ""
        encontrados.append((cuit, tipo))

    # Respaldo: cualquier CUIT legible en la página
    if not encontrados:
        for raw in re.findall(r'<span\s+class=["\']cuit["\']>\s*([\d\-]{11,14})\s*</span>', html, re.I):
            cuit = _fmt_cuit(raw)
            if cuit and cuit not in vistos:
                vistos.add(cuit)
                encontrados.append((cuit, ""))

    return encontrados


def _fetch_detalle(session, cuit: str, tipo_hint: str = "") -> dict | None:
    digits = re.sub(r"\D", "", cuit)
    if len(digits) != 11:
        return None
    url = f"{CUIT_ONLINE_BASE}/detalle/{digits}"
    try:
        time.sleep(0.35)
        r = session.get(url, headers=CUIT_ONLINE_HEADERS, timeout=15, allow_redirects=True)
        if r.status_code != 200:
            return None
        item = _parsear_detalle(_resp_text(r), r.url, tipo_hint)
        if not (item.get("Nombre") or item.get("CUIT")):
            return None
        return item
    except Exception as e:
        print(f"Error obteniendo detalle de {cuit}: {e}")
        return None


def buscar_cuitonline(query: str) -> list:
    """
    Busca por DNI, CUIT/CUIL o nombre en CuitOnline.
    Flujo nuevo (el sitio cambió en 2026):
      1. Si el dato ya es un CUIT -> ir directo a /detalle/<cuit>.
      2. Si no, buscar en search.php y leer los CUIT del listado.
      3. Entrar a cada /detalle/<cuit> y leer title/h1/meta description.
    Devuelve hasta 5 resultados con nombre, CUIT, tipo y (si existe) domicilio.
    """
    q = (query or "").strip()
    if not q:
        return []

    # Normalizar DNI: CuitOnline ahora exige los 8 dígitos (con cero inicial).
    # Ej.: "3552120" -> "03552120"; "12.345.678" -> "12345678".
    digits = re.sub(r"\D", "", q)
    if re.fullmatch(r"[\d.\-]+", q):
        if len(digits) <= 8:
            q = digits.zfill(8)
        elif len(digits) == 11:
            q = digits

    session = requests.Session()

    # 1) CUIT directo
    if len(digits) == 11 and re.fullmatch(r"\d{2}-?\d{8}-?\d", re.sub(r"[.\s]", "", q)):
        item = _fetch_detalle(session, digits)
        return [item] if item else []

    # 2) Búsqueda normal
    try:
        url = f"{CUIT_ONLINE_BASE}/search.php?q={quote_plus(q)}"
        r = session.get(url, headers=CUIT_ONLINE_HEADERS, timeout=15, allow_redirects=True)
        if r.status_code != 200:
            return []
        html = _resp_text(r)

        # A veces redirige directo al detalle único
        if "/detalle/" in r.url:
            item = _parsear_detalle(html, r.url)
            return [item] if (item.get("Nombre") or item.get("CUIT")) else []

        # 3) Listado -> detalle de cada CUIT
        resultados = []
        for cuit, tipo_hint in _cuits_de_busqueda(html)[:5]:
            item = _fetch_detalle(session, cuit, tipo_hint)
            if item:
                resultados.append(item)

        return resultados
    except Exception as e:
        print(f"Error en buscar_cuitonline: {e}")
        return []


def obtener_detalles_pagina(url: str, headers: dict | None = None) -> dict:
    """Compatibilidad con versiones anteriores: detalles de una URL /detalle/."""
    try:
        time.sleep(0.35)
        r = requests.get(url, headers=headers or CUIT_ONLINE_HEADERS, timeout=12, allow_redirects=True)
        if r.status_code != 200:
            return {}
        return _parsear_detalle(_resp_text(r), r.url).get("Detalles", {})
    except Exception as e:
        print(f"Error obteniendo detalles de {url}: {e}")
        return {}


# ═══════════════════════════════════════════════════════════════════════════════
# DETECCIÓN INTELIGENTE DE TIPO DE QUERY
# ═══════════════════════════════════════════════════════════════════════════════

def detectar_tipo_query(query: str) -> str:
    q = query.strip()
    if re.match(r'^\d{7,8}$', q): return 'documento'
    if re.match(r'^\d{2}-\d{8}-\d$', q) or re.match(r'^\d{11}$', q): return 'cuit'
    if re.match(r'^[^@]+@[^@]+\.[^@]+$', q): return 'email'
    if re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', q): return 'ip'
    if re.match(r'^(\+\d{1,3})?[\s\-]?\d{6,15}$', q): return 'telefono'
    if re.match(r'^https?://', q): return 'url'
    return 'usuario'


def generar_variaciones_username(query: str) -> list:
    """Genera variaciones inteligentes del nombre para maximizar hallazgos."""
    v = set()
    v.add(query)
    v.add(query.lower())
    v.add(query.replace(' ', ''))
    v.add(query.replace(' ', '_'))
    v.add(query.replace(' ', '.'))
    v.add(query.replace(' ', '-'))
    v.add(query.lower().replace(' ', ''))
    v.add(query.lower().replace(' ', '_'))
    v.add(query.lower().replace(' ', '.'))
    v.add(query.lower().replace(' ', '-'))
    if ' ' in query:
        partes = query.split()
        if len(partes) >= 2:
            v.add(partes[0][0].lower() + partes[-1].lower())
            v.add(partes[0].lower() + partes[-1][0].lower())
            v.add(partes[0].lower() + partes[-1].lower())
            v.add(partes[-1].lower() + partes[0].lower())
            v.add(partes[-1].lower() + partes[0][0].lower())
            v.add(partes[0].lower() + '_' + partes[-1].lower())
            v.add(partes[0].lower() + '.' + partes[-1].lower())
            v.add(partes[-1].lower() + '_' + partes[0].lower())
            v.add(partes[0][:3].lower() + partes[-1][:3].lower())
    return list(v)


# ═══════════════════════════════════════════════════════════════════════════════
# API: iNATURALIST
# ═══════════════════════════════════════════════════════════════════════════════

def _descubrir_usuarios_inat(query: str) -> list:
    """Descubre usuarios reales en iNaturalist por autocompletado y variaciones."""
    logins = set()
    for term in [query, query.split()[-1] if ' ' in query else query]:
        try:
            url = f"https://api.inaturalist.org/v1/users/autocomplete?q={quote_plus(term)}&per_page=20"
            r = requests.get(url, headers={'User-Agent': UA}, timeout=TIMEOUT)
            if r.status_code == 200:
                for u in r.json().get('results', []):
                    login = u.get('login', '')
                    name = (u.get('name') or '').lower()
                    q_low = query.lower()
                    if (q_low in name or q_low in login or
                        any(p in name or p in login for p in q_low.split())):
                        logins.add(login)
        except Exception:
            pass
    for var in generar_variaciones_username(query):
        logins.add(var)
    return list(logins)


def buscar_inaturalist(query: str, max_pages=5) -> pd.DataFrame:
    """Extrae observaciones geolocalizadas REALES de iNaturalist."""
    usuarios = _descubrir_usuarios_inat(query)
    obs_totales = []
    seen_ids = set()

    for var in usuarios:
        for page in range(1, max_pages + 1):
            try:
                url = (f"https://api.inaturalist.org/v1/observations?"
                       f"user_login={quote_plus(var)}&per_page=200&page={page}"
                       f"&order=desc&order_by=observed_on")
                r = requests.get(url, headers={'User-Agent': UA}, timeout=TIMEOUT)
                if r.status_code != 200:
                    break
                data = r.json()
                results = data.get('results', [])
                if not results:
                    break
                for obs in results:
                    oid = obs.get('id')
                    if oid in seen_ids:
                        continue
                    seen_ids.add(oid)
                    geo = obs.get('geojson')
                    lat, lon = None, None
                    if geo and geo.get('coordinates'):
                        lon, lat = geo['coordinates']
                    place = obs.get('place_guess', '')
                    taxon = obs.get('taxon') or {}
                    obs_totales.append({
                        'id': oid,
                        'lat': lat, 'lon': lon,
                        'Especie': obs.get('species_guess') or taxon.get('name', 'Desconocido'),
                        'Fecha': obs.get('observed_on', ''),
                        'Lugar': place,
                        'Calidad': obs.get('quality_grade', ''),
                        'Usuario': var,
                        'Usuario_Real': obs.get('user', {}).get('name', var),
                        'Plataforma': 'iNaturalist',
                        'URL': f"https://www.inaturalist.org/observations/{oid}",
                    })
            except Exception:
                break

    df = pd.DataFrame(obs_totales)
    if not df.empty and 'Fecha' in df.columns:
        df['Fecha'] = pd.to_datetime(df['Fecha'], errors='coerce')
        df = df.sort_values('Fecha', ascending=False)
    return df


# ═══════════════════════════════════════════════════════════════════════════════
# API: GBIF
# ═══════════════════════════════════════════════════════════════════════════════

def buscar_gbif(query: str, limit=500) -> pd.DataFrame:
    """Extrae registros de biodiversidad reales del GBIF."""
    registros = []
    seen = set()

    def _fetch_gbif(params_str, max_records=300):
        for offset in range(0, max_records, 300):
            try:
                url = f"https://api.gbif.org/v1/occurrence/search?{params_str}&limit=300&offset={offset}"
                r = requests.get(url, headers={'User-Agent': UA}, timeout=TIMEOUT)
                if r.status_code != 200:
                    break
                data = r.json()
                results = data.get('results', [])
                if not results:
                    break
                for rec in results:
                    key = rec.get('key')
                    if key in seen:
                        continue
                    seen.add(key)
                    lat = rec.get('decimalLatitude')
                    lon = rec.get('decimalLongitude')
                    registros.append({
                        'id': key,
                        'lat': lat, 'lon': lon,
                        'Especie': rec.get('species') or rec.get('scientificName', 'Desconocido'),
                        'Fecha': rec.get('eventDate', ''),
                        'Lugar': rec.get('locality') or rec.get('stateProvince', ''),
                        'Pais': rec.get('country', ''),
                        'Registrado_por': rec.get('recordedBy', ''),
                        'Plataforma': 'GBIF',
                        'URL': f"https://www.gbif.org/occurrence/{key}",
                    })
            except Exception:
                break

    _fetch_gbif(f"q={quote_plus(query)}", limit)

    if ' ' in query:
        apellido = query.split()[-1]
        _fetch_gbif(f"recordedBy={quote_plus(apellido)}", min(limit, 300))

    df = pd.DataFrame(registros)
    if not df.empty and 'Fecha' in df.columns:
        df['Fecha'] = pd.to_datetime(df['Fecha'], errors='coerce')
    return df


# ═══════════════════════════════════════════════════════════════════════════════
# API: WAYBACK MACHINE
# ═══════════════════════════════════════════════════════════════════════════════

def buscar_wayback(query: str) -> list:
    """Busca capturas históricas de la persona en Wayback Machine."""
    resultados = []
    urls_check = [
        f"https://twitter.com/{query.replace(' ', '')}",
        f"https://www.instagram.com/{query.replace(' ', '')}/",
        f"https://www.facebook.com/{query.replace(' ', '')}",
        f"https://ebird.org/profile/{query.replace(' ', '')}",
        f"https://www.inaturalist.org/people/{query.replace(' ', '')}",
        f"https://github.com/{query.replace(' ', '')}",
    ]
    for url in urls_check:
        try:
            api = f"https://archive.org/wayback/available?url={quote_plus(url)}"
            r = requests.get(api, headers={'User-Agent': UA}, timeout=8)
            if r.status_code == 200:
                data = r.json()
                snap = data.get('archived_snapshots', {}).get('closest', {})
                if snap.get('available'):
                    resultados.append({
                        'URL_Original': url,
                        'URL_Archivo': snap.get('url', ''),
                        'Fecha_Captura': snap.get('timestamp', ''),
                    })
        except Exception:
            pass
    return resultados


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTRUCCIÓN DE PERFIL GEOGRÁFICO Y TIMELINE
# ═══════════════════════════════════════════════════════════════════════════════

def construir_timeline(df_inat: pd.DataFrame, df_gbif: pd.DataFrame) -> pd.DataFrame:
    """Fusiona datos de múltiples fuentes en un timeline unificado."""
    frames = []
    cols = ['Fecha', 'lat', 'lon', 'Lugar', 'Especie', 'Plataforma', 'URL']

    for df_src in [df_inat, df_gbif]:
        if df_src is not None and not df_src.empty:
            df_copy = df_src.copy()
            if 'Usuario' not in df_copy.columns:
                df_copy['Usuario'] = df_copy.get('Registrado_por', df_copy.get('User_Login', ''))
            use_cols = cols + ['Usuario']
            for c in use_cols:
                if c not in df_copy.columns:
                    df_copy[c] = ''
            frames.append(df_copy[use_cols].copy())

    if not frames:
        return pd.DataFrame()

    df = pd.concat(frames, ignore_index=True)
    df['Fecha'] = pd.to_datetime(df['Fecha'], errors='coerce')
    df = df.dropna(subset=['lat', 'lon'])
    df = df.sort_values('Fecha')
    return df


def analizar_paises_visitados(timeline: pd.DataFrame) -> dict:
    """Analiza en qué países estuvo la persona según coordenadas."""
    paises = {}
    if timeline.empty:
        return paises

    for _, row in timeline.iterrows():
        lat, lon = row.get('lat'), row.get('lon')
        if pd.isna(lat) or pd.isna(lon):
            continue
        lugar = str(row.get('Lugar', ''))
        if ',' in lugar:
            partes = [p.strip() for p in lugar.split(',')]
            pais_candidato = partes[-1]
        else:
            pais_candidato = lugar

        if pais_candidato and len(pais_candidato) > 1:
            if pais_candidato not in paises:
                paises[pais_candidato] = {
                    'primera_vez': row.get('Fecha'),
                    'ultima_vez': row.get('Fecha'),
                    'registros': 0,
                }
            paises[pais_candidato]['registros'] += 1
            paises[pais_candidato]['ultima_vez'] = row.get('Fecha')

    return paises


def calcular_distancia_km(lat1, lon1, lat2, lon2):
    """Calcula distancia entre dos puntos GPS en km (Haversine)."""
    import math
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat/2)**2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon/2)**2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c


def analizar_velocidad_desplazamiento(timeline: pd.DataFrame) -> pd.DataFrame:
    """Detecta saltos geográficos sospechosos (velocidad de desplazamiento)."""
    if timeline.empty or len(timeline) < 2:
        return pd.DataFrame()

    saltos = []
    prev = None
    for _, row in timeline.iterrows():
        if pd.isna(row.get('lat')) or pd.isna(row.get('lon')) or pd.isna(row.get('Fecha')):
            continue
        if prev is not None:
            dist = calcular_distancia_km(prev['lat'], prev['lon'], row['lat'], row['lon'])
            delta = (row['Fecha'] - prev['Fecha']).total_seconds() / 3600
            vel = dist / max(delta, 0.01)
            saltos.append({
                'Desde': prev.get('Lugar', ''),
                'Hasta': row.get('Lugar', ''),
                'Fecha_Desde': prev['Fecha'],
                'Fecha_Hasta': row['Fecha'],
                'Distancia_km': round(dist, 1),
                'Horas': round(delta, 1),
                'Velocidad_kmh': round(vel, 1),
                'Sospechoso': vel > 900,
            })
        prev = row.to_dict()

    return pd.DataFrame(saltos)


# ═══════════════════════════════════════════════════════════════════════════════
# GENERADOR DE ENLACES OSINT
# ═══════════════════════════════════════════════════════════════════════════════

def generar_enlaces_osint(query: str, tipo: str) -> list:
    """Genera enlaces de búsqueda organizados por categoría."""
    q = quote_plus(query)
    qr = query.replace(' ', '')

    enlaces = [
        {"cat": "🌿 Naturaleza", "nombre": "iNaturalist", "url": f"https://www.inaturalist.org/people/{qr}", "prioridad": 1},
        {"cat": "🌿 Naturaleza", "nombre": "eBird", "url": f"https://ebird.org/profile/{qr}", "prioridad": 1},
        {"cat": "💬 Redes", "nombre": "Twitter/X", "url": f"https://twitter.com/{qr}", "prioridad": 1},
        {"cat": "💬 Redes", "nombre": "Instagram", "url": f"https://www.instagram.com/{qr}/", "prioridad": 1},
        {"cat": "💬 Redes", "nombre": "Facebook", "url": f"https://www.facebook.com/search/top/?q={q}", "prioridad": 1},
        {"cat": "💬 Redes", "nombre": "LinkedIn", "url": f"https://www.linkedin.com/search/results/people/?keywords={q}", "prioridad": 1},
        {"cat": "🗺️ Geo/GPS", "nombre": "Strava", "url": f"https://www.strava.com/athletes/search?text={q}", "prioridad": 1},
        {"cat": "🕵️ OSINT", "nombre": "Wayback Machine", "url": f"https://web.archive.org/web/*/{qr}", "prioridad": 1},
        {"cat": "🔎 Deep Search", "nombre": "Google", "url": f'https://www.google.com/search?q="{query}"', "prioridad": 1},
        {"cat": "🔎 Deep Search", "nombre": "Google PDFs", "url": f'https://www.google.com/search?q=filetype:pdf+"{query}"', "prioridad": 1},
        {"cat": "📄 Documentos", "nombre": "CuitOnline", "url": f"https://www.cuitonline.com/search.php?q={q}", "prioridad": 1},
        {"cat": "📄 Documentos", "nombre": "Dateas", "url": f"https://www.dateas.com/es/consulta_cuit_cuil?name=&cuit={qr}", "prioridad": 1},
    ]

    if tipo in ['documento', 'cuit']:
        enlaces.extend([
            {"cat": "📄 Documentos", "nombre": "Boletín Oficial", "url": f"https://www.boletinoficial.gob.ar/search?q={q}", "prioridad": 1},
        ])

    return enlaces


# ═══════════════════════════════════════════════════════════════════════════════
# EJECUCIÓN COMPLETA
# ═══════════════════════════════════════════════════════════════════════════════

def ejecutar_analisis_completo(query: str, progress_callback=None):
    """Ejecuta todas las búsquedas y devuelve un informe completo."""
    tipo = detectar_tipo_query(query)
    resultados = {
        'query': query,
        'tipo': tipo,
        'timestamp': datetime.now().isoformat(),
        'variaciones': generar_variaciones_username(query),
    }

    if progress_callback:
        progress_callback(10, "Buscando en iNaturalist...")
    resultados['inaturalist'] = buscar_inaturalist(query)

    if progress_callback:
        progress_callback(25, "Extrayendo identidad de CuitOnline...")
    resultados['cuitonline'] = buscar_cuitonline(query)

    if progress_callback:
        progress_callback(35, "Buscando en GBIF...")
    resultados['gbif'] = buscar_gbif(query)

    if progress_callback:
        progress_callback(55, "Verificando Wayback Machine...")
    resultados['wayback'] = buscar_wayback(query)

    if progress_callback:
        progress_callback(70, "Construyendo timeline...")
    resultados['timeline'] = construir_timeline(
        resultados['inaturalist'], resultados['gbif']
    )

    if progress_callback:
        progress_callback(80, "Analizando desplazamientos...")
    resultados['desplazamientos'] = analizar_velocidad_desplazamiento(
        resultados['timeline']
    )

    if progress_callback:
        progress_callback(85, "Analizando países visitados...")
    resultados['paises'] = analizar_paises_visitados(resultados['timeline'])

    if progress_callback:
        progress_callback(90, "Generando enlaces OSINT...")
    resultados['enlaces'] = generar_enlaces_osint(query, tipo)

    total_obs = len(resultados['inaturalist']) + len(resultados['gbif'])
    total_geo = len(resultados['timeline'])
    resultados['stats'] = {
        'total_observaciones': total_obs,
        'total_geolocalizadas': total_geo,
        'total_paises': len(resultados['paises']),
        'total_enlaces': len(resultados['enlaces']),
        'total_wayback': len(resultados['wayback']),
        'total_identidades': len(resultados['cuitonline']),
        'tiene_datos_reales': (total_obs > 0 or len(resultados['cuitonline']) > 0),
    }

    if progress_callback:
        progress_callback(100, "Análisis completo.")

    return resultados


# Fix CuitOnline 2026 + ARCA + BCRA (si el archivo esta presente)
try:
    from cuitonline_fix import buscar_cuitonline, obtener_detalles_pagina
except Exception:
    pass
