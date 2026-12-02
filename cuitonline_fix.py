# -*- coding: utf-8 -*-
"""
cuitonline_fix.py — Búsqueda de personas y empresas para Epi-Seek.

Resuelve el problema de CuitOnline y agrega dos fuentes públicas más.

Por qué existe este archivo
---------------------------
CuitOnline cambió en 2025/2026:
  * Ya no publica enlaces /detalle/... en los resultados.
  * Ofusca el texto visible (nombre, domicilio, CUIT en pantalla).
  * Exige DNI de 8 dígitos (con cero inicial).
  * No encuentra nombres con acentos ("María" devuelve 0; "Maria" funciona).

Qué hace este módulo
--------------------
1. Lee los CUIT reales del listado de CuitOnline (esos sí quedan legibles).
2. Entra directo a /detalle/<CUIT sin guiones>.
3. Extrae solo lo que el sitio no ofusca: <title>, <h1>, <meta description>.
4. Normaliza acentos y DNI.
5. Pagina resultados para búsquedas por nombre.
6. Enriquece con la API pública ARCA (Arcadb): DNI, sexo, alta, IVA,
   monotributo, ganancias, actividad, empleador, fallecido.
7. Enriquece con la API pública del BCRA: deudas y cheques rechazados.
8. Si CuitOnline no encuentra un nombre compuesto ("Pedro Alfonso Sanchez"),
   prueba variantes ("Pedro Sanchez") y completa con ARCA.

Cómo instalarlo
---------------
1. Copiá este archivo junto a osint_engine.py.
2. Al FINAL de osint_engine.py agregá estas dos líneas:

       # Fix CuitOnline 2026 + ARCA + BCRA
       try:
           from cuitonline_fix import buscar_cuitonline, obtener_detalles_pagina
       except Exception:
           pass

3. Listo. ejecutar_analisis_completo() usa el nombre global y toma la versión nueva.

Fuentes (todas públicas, sin clave)
-----------------------------------
* CuitOnline      https://www.cuitonline.com
* ARCA / Arcadb   https://arcadb.fastapicloud.dev  (padrón ARCA 2025-11)
* BCRA            https://api.bcra.gob.ar/centraldedeudores/v1.0
"""

from __future__ import annotations

import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from urllib.parse import quote_plus

import requests

BASE = "https://www.cuitonline.com"
BCRA_BASE = "https://api.bcra.gob.ar/centraldedeudores/v1.0/Deudas"
ARCADB_BASE = "https://arcadb.fastapicloud.dev/v1"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
    "Referer": f"{BASE}/",
    "Upgrade-Insecure-Requests": "1",
}

TIMEOUT = 15

MAX_PAGINAS = 3            # CuitOnline: 5 resultados por página -> hasta 15
MAX_RESULTADOS = 15        # tope de CuitOnline
MAX_ARCADB_NOMBRE = 10     # resultados extra de ARCA en búsquedas por nombre
MAX_TOTAL = 20             # tope final de fichas
CON_ARCADB = True
CON_BCRA = True

SITUACIONES = {
    0: "sin situación",
    1: "normal",
    2: "riesgo bajo",
    3: "riesgo medio",
    4: "riesgo alto",
    5: "irrecuperable",
    6: "irrecuperable por disposición técnica",
}

IVA_LABEL = {
    "AC": "Activo",
    "EX": "Exento",
    "NA": "No alcanzado",
    "NI": "No inscripto",
    "AN": "Activo no alcanzado",
    "XN": "Exento no alcanzado",
}
GANANCIAS_LABEL = {
    "AC": "Activo",
    "NC": "No alcanzado",
    "EX": "Exento",
}
SEXO_LABEL = {"M": "Masculino", "F": "Femenino"}


# ─────────────────────────────────────────────────────────────────────────────
# Utilidades
# ─────────────────────────────────────────────────────────────────────────────

def _resp_text(response) -> str:
    """HTML en UTF-8 (CuitOnline no siempre declara el charset)."""
    enc = (response.encoding or "").lower()
    if enc in ("", "iso-8859-1", "latin-1"):
        response.encoding = "utf-8"
    return response.text


def _clean(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    return re.sub(r"\s+", " ", text).strip()


def _sin_acentos(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def _fmt_cuit(digits: str) -> str:
    digits = re.sub(r"\D", "", digits or "")
    if len(digits) == 11:
        return f"{digits[:2]}-{digits[2:10]}-{digits[10]}"
    return ""


def _solo_digitos(text: str) -> str:
    return re.sub(r"\D", "", text or "")


def _meta_content(html: str, name: str) -> str:
    patterns = [
        rf'<meta\s+name=["\']{name}["\']\s+content=["\']([^"\']*)["\']',
        rf'<meta\s+content=["\']([^"\']*)["\']\s+name=["\']{name}["\']',
    ]
    for pat in patterns:
        m = re.search(pat, html, re.I | re.S)
        if m:
            return _clean(m.group(1))
    return ""


def _titulo(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    return _clean(m.group(1)) if m else ""


def _h1(html: str) -> str:
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    return _clean(m.group(1)) if m else ""


def _provincia_legible(valor: str) -> str:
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


def _monto_ar(valor) -> str:
    try:
        return f"${float(valor):,.0f}".replace(",", ".")
    except Exception:
        return "$0"


def _fecha_legible(valor: str) -> str:
    """Convierte '11/01/25 00:00:00' -> '11/01/2025'. Descarta fechas inválidas.

    El padrón mezcla dd/mm/aa y mm/dd/aaaa, y trae años futuros por error.
    Solo se devuelve una fecha que exista de verdad y sea razonable.
    """
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{2,4})", valor or "")
    if not m:
        return ""
    a, b, anio = (int(x) for x in m.groups())
    if anio < 100:
        anio += 2000

    hoy = date.today()
    if anio < 1930 or anio > hoy.year + 1:
        return ""

    # Probar dd/mm y luego mm/dd; quedarse con la primera fecha real.
    for dia, mes in ((a, b), (b, a)):
        try:
            fecha = date(anio, mes, dia)
        except ValueError:
            continue
        if fecha == date(2001, 1, 1):  # placeholder del padrón
            return ""
        return fecha.strftime("%d/%m/%Y")
    return ""


def _label(mapa: dict, codigo: str) -> str:
    codigo = (codigo or "").strip().upper()
    if not codigo:
        return ""
    return mapa.get(codigo, codigo)


# ─────────────────────────────────────────────────────────────────────────────
# Caché simple (evita repetir consultas en cada rerun de Streamlit)
# ─────────────────────────────────────────────────────────────────────────────

_CACHE = {}
_CACHE_LOCK = threading.Lock()
_CACHE_TTL = 900  # 15 minutos
_CACHE_MAX = 500


def _cache_get(clave):
    with _CACHE_LOCK:
        dato = _CACHE.get(clave)
    if not dato:
        return None
    valor, vence = dato
    if time.time() > vence:
        with _CACHE_LOCK:
            _CACHE.pop(clave, None)
        return None
    return valor


def _cache_set(clave, valor):
    with _CACHE_LOCK:
        if len(_CACHE) > _CACHE_MAX:
            _CACHE.clear()
        _CACHE[clave] = (valor, time.time() + _CACHE_TTL)


# ─────────────────────────────────────────────────────────────────────────────
# Parseo de la página de detalle de CuitOnline
# ─────────────────────────────────────────────────────────────────────────────

def _parsear_detalle(html: str, url: str, tipo_hint: str = "") -> dict:
    titulo = _titulo(html)
    h1 = _h1(html)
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
            elif (
                i > 2
                and not low.startswith("cuit")
                and "persona" not in low
                and not localidad
                and not direccion
                and len(parte) > 4
            ):
                direccion = parte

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
        "Fuente": ["CuitOnline"],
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


def _cuits_de_listado(html: str) -> list:
    """Devuelve [(cuit, tipo), ...] del listado, sin duplicados."""
    encontrados = []
    vistos = set()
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

    if not encontrados:
        for raw in re.findall(r'<span\s+class=["\']cuit["\']>\s*([\d\-]{11,14})\s*</span>', html, re.I):
            cuit = _fmt_cuit(raw)
            if cuit and cuit not in vistos:
                vistos.add(cuit)
                encontrados.append((cuit, ""))
    return encontrados


def _fetch_detalle(session, cuit: str, tipo_hint: str = "") -> dict | None:
    digits = _solo_digitos(cuit)
    if len(digits) != 11:
        return None
    try:
        time.sleep(0.30)
        r = session.get(
            f"{BASE}/detalle/{digits}",
            headers=HEADERS, timeout=TIMEOUT, allow_redirects=True,
        )
        if r.status_code != 200:
            return None
        item = _parsear_detalle(_resp_text(r), r.url, tipo_hint)
        return item if (item.get("Nombre") or item.get("CUIT")) else None
    except Exception:
        return None


def _buscar_listado(session, q: str, max_paginas: int = MAX_PAGINAS):
    """Recorre el listado. Devuelve (candidatos, url_redirigida_o_None)."""
    candidatos = []
    vistos = set()
    for pn in range(1, max_paginas + 1):
        url = f"{BASE}/search.php?q={quote_plus(q)}"
        if pn > 1:
            url += f"&pn={pn}"
        try:
            r = session.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        except Exception:
            break
        if r.status_code != 200:
            break
        if "/detalle/" in r.url:
            return [], r.url

        html = _resp_text(r)
        nuevos = 0
        for cuit, tipo in _cuits_de_listado(html):
            if cuit in vistos:
                continue
            vistos.add(cuit)
            candidatos.append((cuit, tipo))
            nuevos += 1

        hits = len(re.findall(r'class=["\']hit["\']', html, re.I))
        if hits < 5 or nuevos == 0:
            break
        time.sleep(0.25)
    return candidatos, None


# ─────────────────────────────────────────────────────────────────────────────
# ARCA / Arcadb — padrón público (sin clave, ~0,6 s por consulta)
# ─────────────────────────────────────────────────────────────────────────────

def _arcadb_get(path: str, params: dict | None = None):
    try:
        r = requests.get(
            f"{ARCADB_BASE}{path}",
            params=params or None,
            headers={"User-Agent": "EpiSeek-OSINT/2.0", "Accept": "application/json"},
            timeout=12,
        )
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:
        return None


def consultar_arcadb_cuit(cuit: str) -> dict | None:
    digits = _solo_digitos(cuit)
    if len(digits) != 11:
        return None
    clave = ("arca_cuit", digits)
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return cacheado
    datos = _arcadb_get(f"/records/{digits}")
    if not isinstance(datos, dict) or not datos.get("cuit"):
        datos = None
    _cache_set(clave, datos)
    return datos


def buscar_arcadb_dni(dni: str) -> list:
    digits = _solo_digitos(dni).zfill(8)
    if len(digits) != 8:
        return []
    clave = ("arca_dni", digits)
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return cacheado
    datos = _arcadb_get("/records", {"dni": digits, "limit": 20})
    items = (datos or {}).get("items") or []
    _cache_set(clave, items)
    return items


def _variantes_nombre(nombre: str) -> list:
    """'Pedro Alfonso Sanchez' -> ['pedro alfonso sanchez', 'pedro sanchez', ...]"""
    q = re.sub(r"\s+", " ", _sin_acentos(nombre or "")).strip()
    if not q:
        return []
    tokens = q.split()
    variantes = [q]

    if len(tokens) >= 3:
        variantes.append(f"{tokens[0]} {tokens[-1]}")
        variantes.append(f"{tokens[-1]} {tokens[0]}")
        variantes.append(" ".join(tokens[1:]))

    conectores = {"de", "del", "la", "las", "los", "y", "da", "das", "do", "dos"}
    sin_con = [t for t in tokens if t.lower() not in conectores]
    if len(sin_con) >= 3:
        variantes.append(f"{sin_con[0]} {sin_con[-1]}")

    if len(tokens) == 2:
        variantes.append(f"{tokens[1]} {tokens[0]}")

    salida = []
    vistos = set()
    for v in variantes:
        v = v.strip()
        if v and v not in vistos:
            vistos.add(v)
            salida.append(v)
    return salida


def _filtrar_por_tokens(items: list, consulta: str) -> list:
    """Deja solo fichas cuyo nombre contenga el primer nombre y el apellido."""
    tokens = [t for t in _sin_acentos(consulta).lower().split() if t]
    if len(tokens) < 2:
        return items
    nucleo = {tokens[0], tokens[-1]}
    filtrados = []
    for it in items:
        nombre = _sin_acentos(it.get("denominacion") or "").lower()
        if all(t in nombre for t in nucleo):
            filtrados.append(it)
    return filtrados or items


def buscar_arcadb_nombre(nombre: str, limite: int = MAX_ARCADB_NOMBRE):
    """Busca por nombre. Devuelve (registros, variante_usada)."""
    clave = ("arca_nombre", nombre.strip().lower(), limite)
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return cacheado

    for variante in _variantes_nombre(nombre):
        datos = _arcadb_get("/records", {"query": variante, "limit": limite})
        items = (datos or {}).get("items") or []
        if items:
            resultado = (_filtrar_por_tokens(items, variante), variante)
            _cache_set(clave, resultado)
            return resultado

    _cache_set(clave, ([], ""))
    return [], ""


def _arcadb_item(rec: dict) -> dict:
    cuit = _fmt_cuit(rec.get("cuit") or "")
    tipo = "Persona Jurídica" if (rec.get("tipo_persona") or "") == "juridica" else "Persona Física"
    sexo = SEXO_LABEL.get((rec.get("sexo") or "").upper(), "")
    return {
        "Nombre": rec.get("denominacion") or "",
        "CUIT": cuit,
        "Tipo": tipo,
        "Genero": sexo,
        "URL": f"{BASE}/detalle/{_solo_digitos(cuit)}" if cuit else "",
        "Fuente": ["ARCA (Arcadb)"],
        "Detalles": {
            "Direccion": "",
            "Localidad": "",
            "Provincia": "",
            "Nacionalidad": "",
            "Actividad": "",
            "Actividades": [],
            "Impuestos": "",
            "Impuestos_Activos": [],
            "Empleador": "",
            "Fecha_Inscripcion": "",
        },
    }


def _merge_arcadb(item: dict, rec: dict) -> dict:
    """Completa una ficha con los datos fiscales de ARCA."""
    det = item.setdefault("Detalles", {})

    if not item.get("CUIT"):
        item["CUIT"] = _fmt_cuit(rec.get("cuit") or "")
    if not item.get("Nombre"):
        item["Nombre"] = rec.get("denominacion") or ""

    tipo_arca = "Persona Jurídica" if (rec.get("tipo_persona") or "") == "juridica" else "Persona Física"
    if not item.get("Tipo") or item.get("Tipo") == "Persona Física":
        item["Tipo"] = tipo_arca

    sexo = SEXO_LABEL.get((rec.get("sexo") or "").upper(), "")
    if sexo:
        det["Sexo"] = sexo
        if not item.get("Genero"):
            item["Genero"] = sexo

    if rec.get("dni") and (rec.get("tipo_persona") or "") == "fisica":
        det["DNI"] = str(rec.get("dni")).zfill(8)

    iva = _label(IVA_LABEL, rec.get("iva") or "")
    if iva:
        det["IVA"] = iva

    mono = (rec.get("monotributo") or "").strip().upper()
    if mono:
        det["Monotributo"] = f"Categoría {mono}"

    gan = _label(GANANCIAS_LABEL, rec.get("ganancias") or "")
    if gan:
        det["Ganancias"] = gan

    actividad = (rec.get("clae_actividad") or "").strip()
    if actividad:
        det["Actividad"] = actividad
    if rec.get("clae"):
        det["CLAE"] = str(rec.get("clae")).strip()

    empleador = (rec.get("empleador") or "").strip().upper()
    if empleador == "S":
        det["Empleador"] = "Sí"
    elif empleador == "N":
        det["Empleador"] = "No"

    if (rec.get("integrante_sociedad") or "").strip().upper() == "S":
        det["Integra_Sociedad"] = "Sí"

    fecha_alta = _fecha_legible(rec.get("fecha_inicio") or "")
    if fecha_alta:
        det["Fecha_Inscripcion"] = fecha_alta

    actualizado = _fecha_legible(rec.get("fecha_vigencia") or "")
    if actualizado:
        det["Actualizado_ARCA"] = actualizado

    if str(rec.get("fallecido") or "").strip() == "1":
        det["Fallecido"] = "Sí"

    item.setdefault("Fuente", [])
    if "ARCA (Arcadb)" not in item["Fuente"]:
        item["Fuente"].append("ARCA (Arcadb)")

    item["ARCADB"] = {
        "tipo_persona": rec.get("tipo_persona") or "",
        "sexo": rec.get("sexo") or "",
        "iva": rec.get("iva") or "",
        "monotributo": rec.get("monotributo") or "",
        "ganancias": rec.get("ganancias") or "",
        "clae": rec.get("clae") or "",
        "clae_actividad": rec.get("clae_actividad") or "",
        "empleador": rec.get("empleador") or "",
        "fallecido": rec.get("fallecido") or "",
        "notas": rec.get("notas") or None,
    }
    return item


def _enriquecer_arcadb(items: list) -> list:
    """Consulta ARCA por CUIT en paralelo para las fichas que aún no lo tienen."""
    if not CON_ARCADB or not items:
        return items

    pendientes = [it for it in items if it.get("CUIT") and not it.get("ARCADB")]
    if not pendientes:
        return items

    with ThreadPoolExecutor(max_workers=8) as ex:
        futuros = {
            ex.submit(consultar_arcadb_cuit, it.get("CUIT") or ""): it
            for it in pendientes
        }
        for fut in as_completed(futuros):
            try:
                rec = fut.result()
            except Exception:
                rec = None
            if rec:
                _merge_arcadb(futuros[fut], rec)
    return items


# ─────────────────────────────────────────────────────────────────────────────
# BCRA — Central de Deudores y Cheques Rechazados (API pública, sin clave)
# ─────────────────────────────────────────────────────────────────────────────

def consultar_bcra(cuit: str, incluir_cheques: bool = True) -> dict:
    digits = _solo_digitos(cuit)
    salida = {
        "ok": False,
        "denominacion": "",
        "periodo": "",
        "entidades": 0,
        "monto_total": 0.0,
        "situacion_max": 0,
        "situacion_texto": "",
        "alertas": [],
        "cheques": {"cantidad": 0, "monto_total": 0.0, "detalles": []},
        "resumen": "Sin datos en BCRA",
        "url": "https://www.bcra.gob.ar/central-de-deudores/",
    }
    if len(digits) != 11:
        return salida

    clave = ("bcra", digits, incluir_cheques)
    cacheado = _cache_get(clave)
    if cacheado is not None:
        return cacheado

    try:
        r = requests.get(f"{BCRA_BASE}/{digits}", timeout=10)
        if r.status_code == 200:
            data = (r.json() or {}).get("results") or {}
            periodos = data.get("periodos") or []
            salida["denominacion"] = data.get("denominacion") or ""
            salida["ok"] = True
            if periodos:
                ult = max(periodos, key=lambda p: p.get("periodo") or "")
                ents = ult.get("entidades") or []
                salida["periodo"] = ult.get("periodo") or ""
                salida["entidades"] = len(ents)
                salida["monto_total"] = sum((e.get("monto") or 0) for e in ents)
                salida["situacion_max"] = max([(e.get("situacion") or 0) for e in ents] or [0])
                salida["situacion_texto"] = SITUACIONES.get(salida["situacion_max"], "")
                salida["alertas"] = [
                    {
                        "entidad": e.get("entidad") or "",
                        "situacion": e.get("situacion") or 0,
                        "monto": e.get("monto") or 0,
                        "dias_atraso": e.get("diasAtrasoPago") or 0,
                        "proceso_jud": bool(e.get("procesoJud")),
                    }
                    for e in ents
                    if (e.get("situacion") or 0) >= 2 or e.get("procesoJud")
                ]
                if salida["monto_total"] > 0:
                    salida["resumen"] = (
                        f"{_monto_ar(salida['monto_total'])} en "
                        f"{salida['entidades']} entidad(es) · "
                        f"peor situación {salida['situacion_max']} "
                        f"({salida['situacion_texto']}) · período {salida['periodo']}"
                    )
                else:
                    salida["resumen"] = "Sin deudas informadas"
            else:
                salida["resumen"] = "Sin deudas informadas"
        elif r.status_code == 404:
            salida["ok"] = True
            salida["resumen"] = "Sin deudas informadas"
        else:
            salida["resumen"] = f"BCRA no respondió ({r.status_code})"
    except Exception:
        salida["resumen"] = "No se pudo consultar BCRA"

    if incluir_cheques and salida["ok"]:
        try:
            time.sleep(0.10)
            rc = requests.get(f"{BCRA_BASE}/ChequesRechazados/{digits}", timeout=10)
            if rc.status_code == 200:
                res = (rc.json() or {}).get("results") or {}
                detalles = []
                for causal in (res.get("causales") or []):
                    for entidad in (causal.get("entidades") or []):
                        for d in (entidad.get("detalle") or []):
                            detalles.append({
                                "causal": causal.get("causal") or "",
                                "fecha": d.get("fechaRechazo") or "",
                                "monto": d.get("monto") or 0,
                                "estado_multa": d.get("estadoMulta") or "",
                                "proceso_jud": bool(d.get("procesoJud")),
                            })
                if detalles:
                    salida["cheques"] = {
                        "cantidad": len(detalles),
                        "monto_total": sum((d["monto"] or 0) for d in detalles),
                        "detalles": detalles[:10],
                    }
        except Exception:
            pass

    _cache_set(clave, salida)
    return salida


def _enriquecer_bcra(items: list) -> list:
    """Consulta BCRA en paralelo para no demorar la búsqueda."""
    if not CON_BCRA or not items:
        return items
    pendientes = [it for it in items if it.get("CUIT") and not it.get("BCRA")]
    if not pendientes:
        return items

    with ThreadPoolExecutor(max_workers=6) as ex:
        futuros = {
            ex.submit(consultar_bcra, it.get("CUIT") or ""): it
            for it in pendientes
        }
        for fut in as_completed(futuros):
            try:
                futuros[fut]["BCRA"] = fut.result()
            except Exception:
                futuros[fut]["BCRA"] = {
                    "ok": False, "resumen": "No se pudo consultar BCRA",
                    "alertas": [], "cheques": {},
                }
    return items


# ─────────────────────────────────────────────────────────────────────────────
# Resumen listo para mostrar en la página
# ─────────────────────────────────────────────────────────────────────────────

def _construir_resumen(item: dict) -> list:
    det = item.get("Detalles") or {}
    lineas = []

    if det.get("DNI"):
        lineas.append(f"DNI: {det['DNI']}")
    if det.get("Sexo"):
        lineas.append(f"Sexo: {det['Sexo']}")
    if det.get("Fallecido"):
        lineas.append("Registro ARCA: persona fallecida")
    if det.get("Fecha_Inscripcion"):
        lineas.append(f"Alta en ARCA: {det['Fecha_Inscripcion']}")
    if det.get("IVA"):
        lineas.append(f"IVA: {det['IVA']}")
    if det.get("Monotributo"):
        lineas.append(f"Monotributo: {det['Monotributo']}")
    if det.get("Ganancias"):
        lineas.append(f"Ganancias: {det['Ganancias']}")
    if det.get("Actividad"):
        lineas.append(f"Actividad: {det['Actividad']}")
    if det.get("Empleador"):
        lineas.append(f"Empleador: {det['Empleador']}")
    if det.get("Integra_Sociedad"):
        lineas.append(f"Integra sociedad: {det['Integra_Sociedad']}")
    if det.get("Actualizado_ARCA"):
        lineas.append(f"Dato ARCA actualizado al: {det['Actualizado_ARCA']}")

    bcra = item.get("BCRA") or {}
    if bcra.get("resumen"):
        lineas.append(f"BCRA: {bcra['resumen']}")
    alertas = sorted(
        bcra.get("alertas") or [],
        key=lambda a: (-(a.get("situacion") or 0), -(a.get("monto") or 0)),
    )
    if alertas:
        a = alertas[0]
        linea = (
            f"BCRA alerta: {a.get('entidad')} · situación {a.get('situacion')} · "
            f"{_monto_ar(a.get('monto'))}"
        )
        if a.get("proceso_jud"):
            linea += " · proceso judicial"
        lineas.append(linea)
    cheques = bcra.get("cheques") or {}
    if cheques.get("cantidad"):
        lineas.append(
            f"Cheques rechazados: {cheques['cantidad']} · "
            f"{_monto_ar(cheques.get('monto_total'))}"
        )

    if not (det.get("Direccion") or det.get("Localidad")) and item.get("Tipo") == "Persona Física":
        lineas.append("Domicilio: no publicado en las fuentes públicas consultadas")

    return lineas


# ─────────────────────────────────────────────────────────────────────────────
# API pública del módulo (misma firma que usa osint_engine.py)
# ─────────────────────────────────────────────────────────────────────────────

def buscar_cuitonline(query: str) -> list:
    """
    Busca por DNI, CUIT/CUIL o nombre.

    Devuelve hasta MAX_TOTAL fichas con nombre, CUIT, tipo, domicilio (si existe),
    datos de ARCA (Arcadb), datos del BCRA y URL del perfil.
    """
    q = (query or "").strip()
    if not q:
        return []

    digitos = _solo_digitos(q)
    es_solo_numeros = bool(re.fullmatch(r"[\d.\-\s]+", q))
    session = requests.Session()
    resultados = []

    # ── CUIT / CUIL directo ────────────────────────────────────────────────
    if es_solo_numeros and len(digitos) == 11:
        item = _fetch_detalle(session, digitos)
        if item:
            resultados.append(item)

        if CON_ARCADB:
            rec = consultar_arcadb_cuit(digitos)
            if rec:
                if resultados:
                    _merge_arcadb(resultados[0], rec)
                else:
                    resultados.append(_merge_arcadb(_arcadb_item(rec), rec))

    # ── DNI ────────────────────────────────────────────────────────────────
    elif es_solo_numeros and len(digitos) <= 8:
        dni = digitos.zfill(8)
        candidatos, _ = _buscar_listado(session, dni)
        for cuit, tipo_hint in candidatos[:MAX_RESULTADOS]:
            item = _fetch_detalle(session, cuit, tipo_hint)
            if item:
                resultados.append(item)

        if CON_ARCADB:
            for rec in buscar_arcadb_dni(dni):
                cuit = _fmt_cuit(rec.get("cuit") or "")
                existente = next((x for x in resultados if x.get("CUIT") == cuit), None)
                if existente:
                    _merge_arcadb(existente, rec)
                elif len(resultados) < MAX_TOTAL:
                    resultados.append(_merge_arcadb(_arcadb_item(rec), rec))

    # ── Número inválido (9 o 10 dígitos) ───────────────────────────────────
    elif es_solo_numeros:
        return []

    # ── Nombre ─────────────────────────────────────────────────────────────
    else:
        qn = re.sub(r"\s+", " ", _sin_acentos(q)).strip()
        candidatos, redirect = _buscar_listado(session, qn)

        if redirect:
            try:
                rr = session.get(redirect, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
                item = _parsear_detalle(_resp_text(rr), rr.url) if rr.status_code == 200 else None
            except Exception:
                item = None
            if item:
                resultados.append(item)
        else:
            for cuit, tipo_hint in candidatos[:MAX_RESULTADOS]:
                item = _fetch_detalle(session, cuit, tipo_hint)
                if item:
                    resultados.append(item)

        # Completar con ARCA (también sirve cuando CuitOnline devuelve 0)
        if CON_ARCADB and len(resultados) < 8:
            recs, _variante = buscar_arcadb_nombre(q, limite=MAX_ARCADB_NOMBRE)
            for rec in recs:
                cuit = _fmt_cuit(rec.get("cuit") or "")
                existente = next((x for x in resultados if x.get("CUIT") == cuit), None)
                if existente:
                    _merge_arcadb(existente, rec)
                elif len(resultados) < MAX_TOTAL:
                    resultados.append(_merge_arcadb(_arcadb_item(rec), rec))

    if not resultados:
        return []

    _enriquecer_arcadb(resultados)
    _enriquecer_bcra(resultados)

    for item in resultados:
        item["Resumen_Datos"] = _construir_resumen(item)

    return resultados


def obtener_detalles_pagina(url: str, headers: dict | None = None) -> dict:
    """Compatibilidad: detalles de una URL /detalle/."""
    try:
        time.sleep(0.30)
        r = requests.get(url, headers=headers or HEADERS, timeout=TIMEOUT, allow_redirects=True)
        if r.status_code != 200:
            return {}
        return _parsear_detalle(_resp_text(r), r.url).get("Detalles", {})
    except Exception:
        return {}
