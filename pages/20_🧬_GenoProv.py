# -*- coding: utf-8 -*-
"""
20_🧬_GenoProv.py
==================
Genómica por provincia: cobertura, latencia y linajes.
Página de vigilancia genómica SARS-CoV-2 basada en data/base_genomica.parquet.
"""

import io
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
DATA_PATH = Path("data/base_genomica.parquet")
DENOM_PATH = Path("data/base_semanal.parquet")
PROV_GEOJSON_PATH = Path("data/provincia.json")
DEPTO_GEOJSON_PATH = Path("data/departamento.json")

VALORES_NO_INFORMADOS = {
    "",
    "sin dato",
    "sin datos",
    "s/d",
    "sin especificar",
    "sin clasificar",
    "nan",
    "none",
    "na",
}

VALORES_SIN_LINAJE = VALORES_NO_INFORMADOS | {
    "sin linaje",
    "no fue posible obtener secuencia",
}

COLUMNAS_EXPORT_RESUMEN = [
    "anio_epi",
    "semana_epi",
    "id_provincia",
    "provincia",
    "n_registros",
    "n_con_resultado",
    "n_exitosos",
    "tasa_exito_pct",
    "latencia_mediana_dias",
    "latencia_p90_dias",
    "n_con_latencia",
    "linaje_dominante",
    "pct_linaje_dominante",
    "cobertura_pct",
]

CLINICA_VACUNA_COLS = [
    ("internado", "Internación"),
    ("cuidado_intensivo", "Cuidado intensivo (UTI)"),
    ("asistencia_respiratoria", "Asistencia respiratoria mecánica"),
    ("grave", "Cuadro grave (internación / UTI / ARM)"),
    ("muy_grave", "Cuadro muy grave (UTI / ARM)"),
    ("fallecido", "Fallecimiento"),
    ("vacuna_esquema_completo", "Vacunación: esquema completo (≥2 dosis)"),
]

CLINICA_CLAVE_5 = [
    "fallecido",
    "grave",
    "internado",
    "cuidado_intensivo",
    "vacuna_esquema_completo",
]


# ---------------------------------------------------------------------------
# Funciones auxiliares
# ---------------------------------------------------------------------------
def limpiar_texto_etario(valor):
    """Corrige problemas de codificación frecuentes en grupo_etario."""
    if pd.isna(valor):
        return "Sin dato"
    return str(valor).replace("a¿os", "años").replace("d¿as", "días").strip()


def es_texto_informado(series: pd.Series, invalidos: set[str] | None = None) -> pd.Series:
    """Devuelve máscara booleana de registros con texto efectivamente informado."""
    invalidos_set = invalidos if invalidos is not None else VALORES_NO_INFORMADOS
    texto = series.fillna("").astype(str).str.strip()
    return ~texto.str.lower().isin(invalidos_set)


def normalizar_id_geo(series: pd.Series, width: int) -> pd.Series:
    """Normaliza códigos geográficos (IN1) conservando ceros a la izquierda."""
    limpio = series.fillna("").astype(str).str.strip()
    limpio = limpio.str.replace(r"\.0$", "", regex=True)
    return limpio.apply(lambda v: v.zfill(width) if v else "0" * width)


def normalizar_nombre_provincia(series: pd.Series) -> pd.Series:
    """Normaliza nombres de provincia para cruce case-insensitive/sin tildes."""
    s = series.fillna("").astype(str).str.strip().str.lower()
    reemplazos = {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ü": "u",
    }
    for orig, dest in reemplazos.items():
        s = s.str.replace(orig, dest, regex=False)
    s = s.replace(
        {
            "ciudad autonoma de buenos aires": "caba",
            "tierra del fuego, antartida e islas del atlantico sur": "tierra del fuego",
        }
    )
    return s


@st.cache_data
def load_genomica_data(path_str: str) -> pd.DataFrame:
    """Carga y normaliza tipos básicos del parquet genómico sin recalcular semanas."""
    path = Path(path_str)
    if not path.exists():
        return pd.DataFrame()

    df = pd.read_parquet(path)

    for col_fecha in ["fecha_apertura", "fecha_recepcion", "fecha_estudio", "fecha_muestra"]:
        if col_fecha in df.columns:
            df[col_fecha] = pd.to_datetime(df[col_fecha], errors="coerce")

    for col_int in ["anio_epi", "semana_epi", "anio"]:
        if col_int in df.columns:
            df[col_int] = pd.to_numeric(df[col_int], errors="coerce").astype("Int64")

    if "id_provincia" in df.columns:
        df["id_provincia"] = normalizar_id_geo(df["id_provincia"], 2)
    if "id_departamento" in df.columns:
        df["id_departamento"] = normalizar_id_geo(df["id_departamento"], 5)

    if "grupo_etario" in df.columns:
        df["grupo_etario"] = df["grupo_etario"].apply(limpiar_texto_etario)
    if "grupo_etario_detalle" in df.columns:
        df["grupo_etario_detalle"] = df["grupo_etario_detalle"].apply(limpiar_texto_etario)

    return df


@st.cache_data
def load_geojson_safe(path_str: str) -> dict | None:
    """Carga GeoJSON de forma segura devolviendo None si falta o es inválido."""
    path = Path(path_str)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


@st.cache_data
def load_denominador_semanal(path_str: str) -> tuple[pd.DataFrame | None, str]:
    """
    Carga data/base_semanal.parquet si existe y tiene PROVINCIA, ANIO, SEMANA, CANTIDAD.
    Retorna (df_denom_normalizado | None, mensaje_estado).
    """
    path = Path(path_str)
    if not path.exists():
        return None, "Sin denominador; se completará al cruzar con el tablero `epitools`."

    try:
        df_den = pd.read_parquet(path)
    except (OSError, ValueError) as exc:
        return None, f"No se pudo leer `data/base_semanal.parquet` ({exc}). Sin denominador."

    requeridas = {"PROVINCIA", "ANIO", "SEMANA", "CANTIDAD"}
    faltantes = requeridas - set(df_den.columns)
    if faltantes:
        return (
            None,
            "Sin denominador; `data/base_semanal.parquet` no contiene las columnas esperadas "
            f"({', '.join(sorted(faltantes))}). Se completará al cruzar con `epitools`.",
        )

    df_den = df_den.copy()
    df_den["prov_key"] = normalizar_nombre_provincia(df_den["PROVINCIA"])
    df_den["ANIO"] = pd.to_numeric(df_den["ANIO"], errors="coerce").astype("Int64")
    df_den["SEMANA"] = pd.to_numeric(df_den["SEMANA"], errors="coerce").astype("Int64")
    df_den["CANTIDAD"] = pd.to_numeric(df_den["CANTIDAD"], errors="coerce").fillna(0)
    df_den = (
        df_den.dropna(subset=["ANIO", "SEMANA"])
        .groupby(["prov_key", "ANIO", "SEMANA"], as_index=False)["CANTIDAD"]
        .sum()
        .rename(columns={"ANIO": "anio_epi", "SEMANA": "semana_epi", "CANTIDAD": "casos_notificados"})
    )
    return df_den, "Denominador semanal cargado desde `data/base_semanal.parquet`."


def obtener_mascaras_resultado(df: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
    """
    Calcula máscaras booleanas consistentes para resultado informado, éxito y fallo.
    - con_resultado: resultado_original informado (no nulo ni 'Sin Datos'/'Sin dato').
    - fallido: exito_secuenciacion == False (o 'no fue posible' en resultado_original).
    - exitoso: con_resultado & (~fallido).
    """
    idx = df.index
    if "resultado_original" in df.columns:
        con_resultado = es_texto_informado(df["resultado_original"], VALORES_NO_INFORMADOS)
        fallo_por_texto = (
            df["resultado_original"]
            .fillna("")
            .astype(str)
            .str.lower()
            .str.contains("no fue posible", regex=False)
        )
    else:
        con_resultado = pd.Series(False, index=idx, dtype=bool)
        fallo_por_texto = pd.Series(False, index=idx, dtype=bool)

    if "exito_secuenciacion" in df.columns:
        exito_raw = df["exito_secuenciacion"].fillna(False).astype(bool)
        fallido = (~exito_raw) | fallo_por_texto
    else:
        fallido = fallo_por_texto

    exitoso = con_resultado & (~fallido)
    return con_resultado, exitoso, fallido


def calcular_latencia_real(df: pd.DataFrame) -> tuple[pd.Series, pd.Series, dict]:
    """
    Calcula latencia real en días priorizando retraso_apertura_recepcion y luego
    retraso_apertura_estudio. Excluye ceros artificiales generados por fechas NaT
    en el ETL y valores negativos (inconsistencias de carga fecha < apertura).
    """
    idx = df.index
    lat_rec = pd.Series(np.nan, index=idx, dtype="float64")
    lat_est = pd.Series(np.nan, index=idx, dtype="float64")

    n_neg_rec = 0
    n_neg_est = 0
    n_nat_rec = 0
    n_nat_est = 0

    if "retraso_apertura_recepcion" in df.columns:
        num_rec = pd.to_numeric(df["retraso_apertura_recepcion"], errors="coerce")
        if "fecha_recepcion" in df.columns and "fecha_apertura" in df.columns:
            fecha_ok = df["fecha_recepcion"].notna() & df["fecha_apertura"].notna()
            n_nat_rec = int((~fecha_ok).sum())
        else:
            fecha_ok = num_rec.notna()
        n_neg_rec = int((fecha_ok & (num_rec < 0)).sum())
        lat_rec = num_rec.where(fecha_ok & (num_rec >= 0))

    if "retraso_apertura_estudio" in df.columns:
        num_est = pd.to_numeric(df["retraso_apertura_estudio"], errors="coerce")
        if "fecha_estudio" in df.columns and "fecha_apertura" in df.columns:
            fecha_ok_est = df["fecha_estudio"].notna() & df["fecha_apertura"].notna()
            n_nat_est = int((~fecha_ok_est).sum())
        else:
            fecha_ok_est = num_est.notna()
        n_neg_est = int((fecha_ok_est & (num_est < 0)).sum())
        lat_est = num_est.where(fecha_ok_est & (num_est >= 0))

    lat_final = lat_rec.combine_first(lat_est)
    fuente = pd.Series("Sin dato", index=idx, dtype="object")
    fuente = fuente.where(lat_est.isna(), "apertura_estudio")
    fuente = fuente.where(lat_rec.isna(), "apertura_recepcion")

    stats = {
        "n_recepcion": int(lat_rec.notna().sum()),
        "n_estudio_fallback": int((lat_rec.isna() & lat_est.notna()).sum()),
        "n_total_real": int(lat_final.notna().sum()),
        "n_neg_rec": n_neg_rec,
        "n_neg_est": n_neg_est,
        "n_nat_rec": n_nat_rec,
        "n_nat_est": n_nat_est,
    }
    return lat_final, fuente, stats


def evaluar_corte_parcial(df_raw: pd.DataFrame) -> tuple[bool, str]:
    """
    Compara el volumen de la última semana epidemiológica (anio_epi, semana_epi)
    contra la mediana de las 4 semanas anteriores del dataset.
    """
    if "anio_epi" not in df_raw.columns or "semana_epi" not in df_raw.columns:
        return False, ""

    semanal = (
        df_raw.dropna(subset=["anio_epi", "semana_epi"])
        .groupby(["anio_epi", "semana_epi"], as_index=False)
        .size()
        .rename(columns={"size": "n"})
        .sort_values(["anio_epi", "semana_epi"])
        .reset_index(drop=True)
    )
    if len(semanal) < 5:
        return False, ""

    ultima = semanal.iloc[-1]
    prev_4 = semanal.iloc[-5:-1]
    mediana_4 = float(prev_4["n"].median())
    n_ult = int(ultima["n"])

    if mediana_4 > 0 and n_ult < 0.5 * mediana_4:
        detalle = (
            f"SE {int(ultima['semana_epi']):02d}/{int(ultima['anio_epi'])}: "
            f"{n_ult:,} registros vs. mediana de {mediana_4:.0f} en las 4 semanas anteriores."
        )
        return True, detalle
    return False, ""


def calcular_shannon(conteos: pd.Series) -> float:
    """Calcula el índice de diversidad de Shannon (H = -sum(p * ln(p)))."""
    total = conteos.sum()
    if total < 2:
        return np.nan
    probs = conteos[conteos > 0] / total
    return float(-(probs * np.log(probs)).sum())


def construir_resumen_agrupado(
    df: pd.DataFrame,
    group_cols: list[str],
    df_denom: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Construye el resumen de métricas genómicas agrupado por `group_cols`.
    Reutilizable tanto para la tabla por provincia como para el resumen semanal exportable.
    """
    if df.empty or any(c not in df.columns for c in group_cols):
        return pd.DataFrame()

    trabajo = df.copy()
    con_res, exitoso, _ = obtener_mascaras_resultado(trabajo)
    lat_real, _, _ = calcular_latencia_real(trabajo)

    trabajo["_con_res"] = con_res.astype(int)
    trabajo["_exitoso"] = exitoso.astype(int)
    trabajo["_lat"] = lat_real

    if "linaje" in trabajo.columns:
        lin_valido = es_texto_informado(trabajo["linaje"], VALORES_SIN_LINAJE)
        trabajo["_linaje_valido"] = trabajo["linaje"].where(lin_valido)
    else:
        trabajo["_linaje_valido"] = np.nan

    # Agregación numérica base
    res = (
        trabajo.groupby(group_cols, dropna=False)
        .agg(
            n_registros=("_con_res", "size"),
            n_con_resultado=("_con_res", "sum"),
            n_exitosos=("_exitoso", "sum"),
            latencia_mediana_dias=("_lat", "median"),
            latencia_p90_dias=("_lat", lambda s: s.dropna().quantile(0.90) if s.notna().any() else np.nan),
            n_con_latencia=("_lat", lambda s: int(s.notna().sum())),
        )
        .reset_index()
    )

    res["tasa_exito_pct"] = np.where(
        res["n_con_resultado"] > 0,
        (res["n_exitosos"] / res["n_con_resultado"]) * 100.0,
        np.nan,
    )

    # Linaje dominante por grupo (excluyendo 'Sin linaje' / 'Sin dato' / fallos)
    validos_lin = trabajo.dropna(subset=["_linaje_valido"])
    if not validos_lin.empty:
        conteos_lin = (
            validos_lin.groupby(group_cols + ["_linaje_valido"], dropna=False)
            .size()
            .reset_index(name="n_lin")
        )
        totales_lin = (
            conteos_lin.groupby(group_cols, dropna=False)["n_lin"]
            .sum()
            .reset_index(name="_n_con_lin")
        )
        dom = (
            conteos_lin.sort_values(
                group_cols + ["n_lin", "_linaje_valido"],
                ascending=[True] * len(group_cols) + [False, True],
            )
            .drop_duplicates(subset=group_cols)
            .merge(totales_lin, on=group_cols, how="left")
        )
        dom["linaje_dominante"] = dom["_linaje_valido"]
        dom["pct_linaje_dominante"] = np.where(
            dom["_n_con_lin"] > 0,
            (dom["n_lin"] / dom["_n_con_lin"]) * 100.0,
            np.nan,
        )
        res = res.merge(
            dom[group_cols + ["linaje_dominante", "pct_linaje_dominante"]],
            on=group_cols,
            how="left",
        )
    else:
        res["linaje_dominante"] = "Sin dato"
        res["pct_linaje_dominante"] = np.nan

    res["linaje_dominante"] = res["linaje_dominante"].fillna("Sin dato")

    # Cobertura con denominador semanal si está disponible
    res["cobertura_pct"] = np.nan
    if df_denom is not None and not df_denom.empty and "provincia" in group_cols:
        res["_prov_key"] = normalizar_nombre_provincia(res["provincia"])
        if {"anio_epi", "semana_epi"}.issubset(group_cols):
            join_cols = ["_prov_key", "anio_epi", "semana_epi"]
            den_grp = df_denom.rename(columns={"prov_key": "_prov_key"})
        else:
            # Si el resumen agrega varias semanas, limitar al rango filtrado presente en df
            pares_filtrados = (
                trabajo[["anio_epi", "semana_epi"]].dropna().drop_duplicates()
                if {"anio_epi", "semana_epi"}.issubset(trabajo.columns)
                else pd.DataFrame()
            )
            den_filt = df_denom
            if not pares_filtrados.empty:
                den_filt = df_denom.merge(pares_filtrados, on=["anio_epi", "semana_epi"], how="inner")
            den_grp = (
                den_filt.groupby("prov_key", as_index=False)["casos_notificados"]
                .sum()
                .rename(columns={"prov_key": "_prov_key"})
            )
            join_cols = ["_prov_key"]

        res = res.merge(den_grp, on=join_cols, how="left")
        res["cobertura_pct"] = np.where(
            res["casos_notificados"].fillna(0) > 0,
            (res["n_exitosos"] / res["casos_notificados"]) * 100.0,
            np.nan,
        )
        res = res.drop(columns=["_prov_key", "casos_notificados"], errors="ignore")

    return res


def formatear_tabla_display(df_res: pd.DataFrame) -> pd.DataFrame:
    """Prepara una copia legible para Streamlit mostrando 'Sin dato' en NaNs."""
    out = df_res.copy()
    pct_cols = ["tasa_exito_pct", "pct_linaje_dominante", "cobertura_pct"]
    lat_cols = ["latencia_mediana_dias", "latencia_p90_dias"]

    for col in pct_cols:
        if col in out.columns:
            out[col] = out[col].apply(lambda v: f"{v:.1f}%" if pd.notna(v) else "Sin dato")
    for col in lat_cols:
        if col in out.columns:
            out[col] = out[col].apply(lambda v: f"{v:.1f}" if pd.notna(v) else "Sin dato")
    return out


def preparar_export_resumen(df_filtrada: pd.DataFrame, df_denom: pd.DataFrame | None) -> pd.DataFrame:
    """
    Genera la tabla exportable con las 14 columnas exactas solicitadas.
    """
    group_cols = ["anio_epi", "semana_epi", "id_provincia", "provincia"]
    faltantes = [c for c in group_cols if c not in df_filtrada.columns]
    if faltantes or df_filtrada.empty:
        return pd.DataFrame(columns=COLUMNAS_EXPORT_RESUMEN)

    res = construir_resumen_agrupado(df_filtrada, group_cols, df_denom=df_denom)
    if res.empty:
        return pd.DataFrame(columns=COLUMNAS_EXPORT_RESUMEN)

    for col in COLUMNAS_EXPORT_RESUMEN:
        if col not in res.columns:
            res[col] = np.nan

    res = res[COLUMNAS_EXPORT_RESUMEN].sort_values(
        ["anio_epi", "semana_epi", "provincia"], ascending=[False, False, True]
    )
    for col in ["tasa_exito_pct", "latencia_mediana_dias", "latencia_p90_dias", "pct_linaje_dominante", "cobertura_pct"]:
        res[col] = pd.to_numeric(res[col], errors="coerce").round(2)
    return res.reset_index(drop=True)


def render_choropleth(
    df_map: pd.DataFrame,
    geojson: dict,
    locations_col: str,
    color_col: str,
    hover_name_col: str,
    hover_data: dict,
    titulo: str,
    color_scale: str = "Viridis",
    center: dict | None = None,
    zoom: float = 3.1,
) -> go.Figure:
    """Construye mapa coroplético compatible con Plotly 5/6 usando featureidkey properties.in1."""
    centro = center or {"lat": -38.4161, "lon": -63.6167}
    if hasattr(px, "choropleth_map"):
        fig = px.choropleth_map(
            df_map,
            geojson=geojson,
            locations=locations_col,
            featureidkey="properties.in1",
            color=color_col,
            hover_name=hover_name_col,
            hover_data=hover_data,
            title=titulo,
            map_style="carto-positron",
            center=centro,
            zoom=zoom,
            color_continuous_scale=color_scale,
            opacity=0.78,
        )
    else:
        fig = px.choropleth_mapbox(
            df_map,
            geojson=geojson,
            locations=locations_col,
            featureidkey="properties.in1",
            color=color_col,
            hover_name=hover_name_col,
            hover_data=hover_data,
            title=titulo,
            mapbox_style="carto-positron",
            center=centro,
            zoom=zoom,
            color_continuous_scale=color_scale,
            opacity=0.78,
        )
    fig.update_layout(height=540, margin={"r": 0, "t": 44, "l": 0, "b": 0})
    return fig


def dataframe_a_excel_bytes(df_export: pd.DataFrame, sheet_name: str = "ResumenProvincia") -> bytes:
    """Serializa un DataFrame a bytes .xlsx usando xlsxwriter u openpyxl."""
    buffer = io.BytesIO()
    engine = "xlsxwriter"
    try:
        with pd.ExcelWriter(buffer, engine=engine) as writer:
            df_export.to_excel(writer, index=False, sheet_name=sheet_name)
    except ImportError:
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            df_export.to_excel(writer, index=False, sheet_name=sheet_name)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Carga inicial
# ---------------------------------------------------------------------------
df_raw = load_genomica_data(str(DATA_PATH))
if df_raw.empty:
    st.title("🧬 Genómica por provincia: cobertura, latencia y linajes")
    st.error(f"No se encontró o está vacío el archivo `{DATA_PATH}`.")
    st.stop()

geojson_prov = load_geojson_safe(str(PROV_GEOJSON_PATH))
geojson_depto = load_geojson_safe(str(DEPTO_GEOJSON_PATH))
df_denom, msg_denom = load_denominador_semanal(str(DENOM_PATH))

# ---------------------------------------------------------------------------
# Encabezado y corte temporal real (sin datetime.now())
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .genoprov-title { color: #1e3a8a; font-weight: 800; margin-bottom: 0.2rem; }
    .genoprov-sub { color: #475569; font-size: 0.95rem; margin-bottom: 0.8rem; }
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    '<h1 class="genoprov-title">🧬 Genómica por provincia: cobertura, latencia y linajes</h1>',
    unsafe_allow_html=True,
)

if "fecha_apertura" in df_raw.columns and df_raw["fecha_apertura"].notna().any():
    fecha_max_dataset = df_raw["fecha_apertura"].max()
    fecha_max_str = fecha_max_dataset.strftime("%d/%m/%Y")
else:
    fecha_max_dataset = None
    fecha_max_str = "Sin dato"

st.markdown(f'<p class="genoprov-sub"><strong>Datos hasta {fecha_max_str}</strong> (fecha máxima real de <code>fecha_apertura</code> en el parquet).</p>', unsafe_allow_html=True)

es_parcial, detalle_corte = evaluar_corte_parcial(df_raw)
if es_parcial:
    st.warning(f"⚠️ **Última semana con corte parcial** — {detalle_corte}")

# ---------------------------------------------------------------------------
# Sidebar - Filtros
# ---------------------------------------------------------------------------
st.sidebar.header("🔬 Filtros — Genómica Provincial")

df_filt = df_raw.copy()

# 1. Año epidemiológico y semana epidemiológica (anio_epi + semana_epi)
if "anio_epi" in df_filt.columns and df_filt["anio_epi"].notna().any():
    anios_disp = sorted(df_filt["anio_epi"].dropna().astype(int).unique().tolist())
    anios_sel = st.sidebar.multiselect(
        "Año epidemiológico (anio_epi)",
        options=anios_disp,
        default=anios_disp,
        key="gp_anios",
    )
    if anios_sel:
        df_filt = df_filt[df_filt["anio_epi"].isin(anios_sel)]
    else:
        df_filt = df_filt.iloc[0:0]

if "semana_epi" in df_filt.columns and df_filt["semana_epi"].notna().any():
    sem_min = int(df_filt["semana_epi"].min())
    sem_max = int(df_filt["semana_epi"].max())
    if sem_min < sem_max:
        rango_sem = st.sidebar.slider(
            "Semana epidemiológica (semana_epi)",
            min_value=sem_min,
            max_value=sem_max,
            value=(sem_min, sem_max),
            key="gp_semanas",
        )
        df_filt = df_filt[
            (df_filt["semana_epi"] >= rango_sem[0]) & (df_filt["semana_epi"] <= rango_sem[1])
        ]
    else:
        st.sidebar.info(f"Semana epidemiológica disponible: SE {sem_min:02d}")

# 2. Provincia con opción "Todas"
prov_sel = "Todas"
if "provincia" in df_filt.columns:
    provs_unicas = df_raw["provincia"].dropna().astype(str).unique().tolist()
    provs_validas = sorted([p for p in provs_unicas if p.strip().lower() not in VALORES_NO_INFORMADOS])
    provs_no_inf = sorted([p for p in provs_unicas if p.strip().lower() in VALORES_NO_INFORMADOS])
    opciones_prov = ["Todas"] + provs_validas + provs_no_inf
    prov_sel = st.sidebar.selectbox("📍 Provincia", opciones_prov, key="gp_prov")
    if prov_sel != "Todas":
        df_filt = df_filt[df_filt["provincia"].astype(str) == prov_sel]

# 3. Departamento solo cuando se elija una provincia
if prov_sel != "Todas" and "departamento" in df_filt.columns:
    deptos_unicos = sorted(df_filt["departamento"].dropna().astype(str).unique().tolist())
    if deptos_unicos:
        depto_sel = st.sidebar.selectbox(
            "🏘️ Departamento",
            ["Todos"] + deptos_unicos,
            key="gp_depto",
        )
        if depto_sel != "Todos":
            df_filt = df_filt[df_filt["departamento"].astype(str) == depto_sel]

# 4. Linaje
if "linaje" in df_filt.columns:
    linajes_unicos = df_raw["linaje"].dropna().astype(str).unique().tolist()
    linajes_validos = sorted([l for l in linajes_unicos if l.strip().lower() not in VALORES_SIN_LINAJE])
    linajes_otros = sorted([l for l in linajes_unicos if l.strip().lower() in VALORES_SIN_LINAJE])
    linaje_sel = st.sidebar.selectbox(
        "🧬 Linaje",
        ["Todos"] + linajes_validos + linajes_otros,
        key="gp_linaje",
    )
    if linaje_sel != "Todos":
        df_filt = df_filt[df_filt["linaje"].astype(str) == linaje_sel]

# 5. Estado de secuenciación
if "exito_secuenciacion" in df_filt.columns or "resultado_original" in df_filt.columns:
    estado_sec = st.sidebar.radio(
        "🧪 Estado de secuenciación",
        ["Todos", "Solo exitosos", "Solo fallidos"],
        key="gp_estado_sec",
    )
    if estado_sec != "Todos":
        _, mask_exito, mask_fallo = obtener_mascaras_resultado(df_filt)
        if estado_sec == "Solo exitosos":
            df_filt = df_filt[mask_exito]
        elif estado_sec == "Solo fallidos":
            df_filt = df_filt[mask_fallo]

# 6. Sexo y grupo etario si existen
if "sexo" in df_filt.columns:
    sexos_disp = ["Todos"] + sorted(df_raw["sexo"].dropna().astype(str).unique().tolist())
    sexo_sel = st.sidebar.selectbox("👤 Sexo", sexos_disp, key="gp_sexo")
    if sexo_sel != "Todos":
        df_filt = df_filt[df_filt["sexo"].astype(str) == sexo_sel]

if "grupo_etario" in df_filt.columns:
    grupos_disp = ["Todos"] + sorted(df_raw["grupo_etario"].dropna().astype(str).unique().tolist())
    grupo_sel = st.sidebar.selectbox("📊 Grupo etario", grupos_disp, key="gp_grupo_etario")
    if grupo_sel != "Todos":
        df_filt = df_filt[df_filt["grupo_etario"].astype(str) == grupo_sel]

st.sidebar.markdown("---")
st.sidebar.metric("Registros después del filtro", f"{len(df_filt):,} / {len(df_raw):,}")

st.info(f"📊 **Registros seleccionados tras aplicar filtros:** **{len(df_filt):,}** (de {len(df_raw):,} totales en la base).")

if df_filt.empty:
    st.warning("No quedaron registros con los filtros seleccionados. Ajustá los criterios en la barra lateral.")
    st.stop()

# ---------------------------------------------------------------------------
# KPIs principales
# ---------------------------------------------------------------------------
con_res_mask, exito_mask, fallo_mask = obtener_mascaras_resultado(df_filt)
n_filtrados = len(df_filt)
n_con_resultado = int(con_res_mask.sum())
n_exitosos = int(exito_mask.sum())

if "provincia" in df_filt.columns:
    prov_informada_mask = es_texto_informado(df_filt["provincia"], VALORES_NO_INFORMADOS)
    n_provincias = int(df_filt.loc[prov_informada_mask, "provincia"].nunique())
    n_sin_prov = int((~prov_informada_mask).sum())
else:
    n_provincias = 0
    n_sin_prov = n_filtrados

if "linaje" in df_filt.columns:
    lin_valido_mask = es_texto_informado(df_filt["linaje"], VALORES_SIN_LINAJE)
    n_linajes = int(df_filt.loc[lin_valido_mask, "linaje"].nunique())
else:
    n_linajes = 0

tasa_exito_global = (n_exitosos / n_con_resultado * 100.0) if n_con_resultado > 0 else np.nan
lat_series, _, lat_stats = calcular_latencia_real(df_filt)
lat_mediana_global = float(lat_series.median()) if lat_stats["n_total_real"] > 0 else np.nan

# Resumen provincial para KPI de cobertura y tabla principal
cols_grp_prov = [c for c in ["id_provincia", "provincia"] if c in df_filt.columns]
res_prov_df = construir_resumen_agrupado(df_filt, cols_grp_prov, df_denom=df_denom) if cols_grp_prov else pd.DataFrame()

cobertura_global_str = "Sin denominador"
cobertura_global_cap = "Sin denominador (`base_semanal.parquet` no disponible)"
if df_denom is not None and not res_prov_df.empty and "cobertura_pct" in res_prov_df.columns:
    # Cobertura global ponderada si hay match
    pares_act = df_filt[["anio_epi", "semana_epi"]].dropna().drop_duplicates() if {"anio_epi", "semana_epi"}.issubset(df_filt.columns) else pd.DataFrame()
    den_match = df_denom.merge(pares_act, on=["anio_epi", "semana_epi"], how="inner") if not pares_act.empty else df_denom
    if "provincia" in df_filt.columns:
        provs_key_filt = normalizar_nombre_provincia(df_filt["provincia"]).unique().tolist()
        den_match = den_match[den_match["prov_key"].isin(provs_key_filt)]
    total_notif = float(den_match["casos_notificados"].sum()) if not den_match.empty else 0.0
    if total_notif > 0:
        cob_val = n_exitosos / total_notif * 100.0
        cobertura_global_str = f"{cob_val:.2f}%"
        cobertura_global_cap = f"{n_exitosos:,} exitosos / {int(total_notif):,} notificados"

k1, k2, k3, k4, k5, k6 = st.columns(6)
with k1:
    st.metric("Registros filtrados", f"{n_filtrados:,}")
    st.caption("Total tras filtros")
with k2:
    st.metric("Provincias con datos", f"{n_provincias}")
    st.caption(f"Excluye 'Sin Datos' (n={n_sin_prov:,})" if n_sin_prov > 0 else "Jurisdicciones informadas")
with k3:
    st.metric("Linajes detectados", f"{n_linajes}")
    st.caption("Excluye sin linaje/fallos")
with k4:
    st.metric(
        "Tasa éxito sec.",
        f"{tasa_exito_global:.1f}%" if pd.notna(tasa_exito_global) else "Sin dato",
    )
    st.caption(
        f"{n_exitosos:,} / {n_con_resultado:,} con resultado"
        if n_con_resultado > 0
        else "Sin resultado_original informado"
    )
with k5:
    st.metric(
        "Latencia mediana",
        f"{lat_mediana_global:.1f} d" if pd.notna(lat_mediana_global) else "Sin dato",
    )
    st.caption(
        f"n={lat_stats['n_total_real']:,} con fecha real"
        if lat_stats["n_total_real"] > 0
        else "Sin fechas reales ≥ 0 d"
    )
with k6:
    st.metric("Cobertura genómica", cobertura_global_str)
    st.caption(cobertura_global_cap)

st.markdown("---")

# ---------------------------------------------------------------------------
# Pestañas principales
# ---------------------------------------------------------------------------
tab_prov, tab_lin, tab_calidad, tab_clinica, tab_export = st.tabs(
    [
        "🗺️ Provincias y Latencia",
        "🧬 Linajes y Diversidad",
        "🔬 Calidad del Dato",
        "🏥 Clínica y Vacunas",
        "💾 Exportación",
    ]
)

# ===========================================================================
# TAB 1: PANEL POR PROVINCIA, MAPAS Y HEATMAPS
# ===========================================================================
with tab_prov:
    st.subheader("Resumen por provincia")
    st.caption(
        "Tasa de éxito calculada solo sobre registros con `resultado_original` informado. "
        "Latencia calculada primero con `retraso_apertura_recepcion` (con `fecha_recepcion` real ≥ 0 días) "
        "y luego `retraso_apertura_estudio` como respaldo."
    )

    if not res_prov_df.empty:
        cols_tabla_prov = [
            c
            for c in [
                "provincia",
                "id_provincia",
                "n_registros",
                "n_con_resultado",
                "n_exitosos",
                "tasa_exito_pct",
                "latencia_mediana_dias",
                "latencia_p90_dias",
                "n_con_latencia",
                "linaje_dominante",
                "pct_linaje_dominante",
                "cobertura_pct",
            ]
            if c in res_prov_df.columns
        ]
        tabla_prov_ord = res_prov_df[cols_tabla_prov].sort_values("n_registros", ascending=False)
        st.dataframe(formatear_tabla_display(tabla_prov_ord), use_container_width=True, hide_index=True)
    else:
        st.warning("Faltan columnas geográficas (`provincia` / `id_provincia`) para armar el resumen.")

    st.markdown("---")
    st.subheader("Cobertura con denominador externo")
    if df_denom is None:
        st.info(f"ℹ️ {msg_denom}")
    else:
        st.success(
            f"✅ {msg_denom} "
            "**Supuesto del cruce:** se emparejan `provincia` (normalizada), `anio_epi == ANIO` y "
            "`semana_epi == SEMANA`, calculando `cobertura_pct = n_exitosos_genomica / casos_notificados * 100`."
        )

    st.markdown("---")
    st.subheader("Distribución espacial (mapa por provincia)")

    if not res_prov_df.empty and "id_provincia" in res_prov_df.columns:
        metricas_mapa = {
            "Registros secuenciados (n)": ("n_registros", "Blues"),
            "Tasa de éxito (%)": ("tasa_exito_pct", "RdYlGn"),
            "Latencia mediana (días)": ("latencia_mediana_dias", "YlOrRd"),
        }
        if df_denom is not None and res_prov_df["cobertura_pct"].notna().any():
            metricas_mapa["Cobertura genómica (%)"] = ("cobertura_pct", "Viridis")

        metrica_sel = st.selectbox("Variable a visualizar en mapa / ranking", list(metricas_mapa.keys()), key="gp_map_var")
        col_map_val, escala_map = metricas_mapa[metrica_sel]

        df_map_prov = res_prov_df.copy()
        if "provincia" in df_map_prov.columns:
            df_map_prov = df_map_prov[es_texto_informado(df_map_prov["provincia"], VALORES_NO_INFORMADOS)]

        # Consolidar por id_provincia usando el ID propio de la base
        df_map_valid = df_map_prov.dropna(subset=[col_map_val]).copy()

        col_m1, col_m2 = st.columns([1.15, 0.85])
        with col_m1:
            if geojson_prov is not None and not df_map_valid.empty:
                ids_geojson = {
                    str(feat.get("properties", {}).get("in1", "")).zfill(2)
                    for feat in geojson_prov.get("features", [])
                }
                df_map_geo = df_map_valid[df_map_valid["id_provincia"].isin(ids_geojson)].copy()
                if not df_map_geo.empty:
                    fig_prov = render_choropleth(
                        df_map_geo,
                        geojson=geojson_prov,
                        locations_col="id_provincia",
                        color_col=col_map_val,
                        hover_name_col="provincia" if "provincia" in df_map_geo.columns else "id_provincia",
                        hover_data={
                            "id_provincia": True,
                            "n_registros": True,
                            "n_con_resultado": True,
                            "n_exitosos": True,
                            "n_con_latencia": True,
                        },
                        titulo=f"{metrica_sel} por provincia (ID de base)",
                        color_scale=escala_map,
                    )
                    st.plotly_chart(fig_prov, use_container_width=True)
                else:
                    st.info("Los `id_provincia` filtrados no coinciden con `properties.in1` del GeoJSON; se muestra gráfico de barras.")
            elif geojson_prov is None:
                st.info("No se encontró `data/provincia.json`; se muestra la comparación en barras y tabla.")
            else:
                st.info("No hay valores numéricos válidos para mapear esta métrica con los filtros actuales.")

        with col_m2:
            if not df_map_valid.empty:
                df_bar_prov = df_map_valid.sort_values(col_map_val, ascending=True)
                fig_bar_prov = px.bar(
                    df_bar_prov,
                    x=col_map_val,
                    y="provincia" if "provincia" in df_bar_prov.columns else "id_provincia",
                    orientation="h",
                    color=col_map_val,
                    color_continuous_scale=escala_map,
                    hover_data=["n_registros", "n_con_resultado", "n_exitosos", "n_con_latencia"],
                    title=f"Ranking provincial: {metrica_sel}",
                )
                fig_bar_prov.update_layout(height=540, yaxis_title="", xaxis_title=metrica_sel)
                st.plotly_chart(fig_bar_prov, use_container_width=True)

        # Mapa departamental opcional cuando se selecciona una sola provincia
        if (
            prov_sel != "Todas"
            and geojson_depto is not None
            and "id_departamento" in df_filt.columns
            and "departamento" in df_filt.columns
        ):
            st.markdown("#### Detalle por departamento (provincia seleccionada)")
            df_dep = df_filt[es_texto_informado(df_filt["departamento"], VALORES_NO_INFORMADOS)]
            if not df_dep.empty:
                res_dep = construir_resumen_agrupado(df_dep, ["id_departamento", "departamento"])
                res_dep_val = res_dep.dropna(subset=[col_map_val]) if col_map_val in res_dep.columns else res_dep
                if not res_dep_val.empty:
                    fig_dep = render_choropleth(
                        res_dep_val,
                        geojson=geojson_depto,
                        locations_col="id_departamento",
                        color_col=col_map_val if col_map_val in res_dep_val.columns else "n_registros",
                        hover_name_col="departamento",
                        hover_data={"n_registros": True, "n_con_resultado": True, "n_exitosos": True},
                        titulo=f"{prov_sel} — {metrica_sel} por departamento",
                        color_scale=escala_map,
                        zoom=4.8,
                    )
                    st.plotly_chart(fig_dep, use_container_width=True)

    st.markdown("---")
    st.subheader("Mapas de calor: Provincia × Semana epidemiológica")

    if {"provincia", "anio_epi", "semana_epi"}.issubset(df_filt.columns):
        df_hm = df_filt[es_texto_informado(df_filt["provincia"], VALORES_NO_INFORMADOS)].dropna(
            subset=["anio_epi", "semana_epi"]
        ).copy()
        if not df_hm.empty:
            df_hm["sem_ord"] = df_hm["anio_epi"].astype(int) * 100 + df_hm["semana_epi"].astype(int)
            df_hm["sem_label"] = (
                df_hm["anio_epi"].astype(int).astype(str)
                + "-SE"
                + df_hm["semana_epi"].astype(int).astype(str).str.zfill(2)
            )
            res_hm = construir_resumen_agrupado(df_hm, ["provincia", "sem_ord", "sem_label"])
            semanas_ordenadas = (
                res_hm[["sem_ord", "sem_label"]]
                .drop_duplicates()
                .sort_values("sem_ord")["sem_label"]
                .tolist()
            )
            provs_ordenadas = sorted(res_hm["provincia"].unique().tolist())

            col_h1, col_h2 = st.columns(2)
            with col_h1:
                piv_lat = res_hm.pivot(index="provincia", columns="sem_label", values="latencia_mediana_dias").reindex(
                    index=provs_ordenadas, columns=semanas_ordenadas
                )
                piv_n_lat = res_hm.pivot(index="provincia", columns="sem_label", values="n_con_latencia").reindex(
                    index=provs_ordenadas, columns=semanas_ordenadas
                )
                if piv_lat.notna().any().any():
                    fig_hm_lat = px.imshow(
                        piv_lat,
                        color_continuous_scale="YlOrRd",
                        aspect="auto",
                        labels=dict(x="Semana Epi", y="Provincia", color="Días"),
                        title="Latencia mediana (días) — Provincia × Semana",
                    )
                    fig_hm_lat.update_traces(
                        customdata=piv_n_lat.fillna(0).values,
                        hovertemplate="Provincia: %{y}<br>Semana: %{x}<br>Latencia mediana: %{z:.1f} d<br>n con latencia: %{customdata:.0f}<extra></extra>",
                    )
                    fig_hm_lat.update_layout(height=500)
                    st.plotly_chart(fig_hm_lat, use_container_width=True)
                else:
                    st.info("Sin registros con latencia real para construir el heatmap provincia × semana.")

            with col_h2:
                piv_ex = res_hm.pivot(index="provincia", columns="sem_label", values="tasa_exito_pct").reindex(
                    index=provs_ordenadas, columns=semanas_ordenadas
                )
                piv_n_res = res_hm.pivot(index="provincia", columns="sem_label", values="n_con_resultado").reindex(
                    index=provs_ordenadas, columns=semanas_ordenadas
                )
                if piv_ex.notna().any().any():
                    fig_hm_ex = px.imshow(
                        piv_ex,
                        color_continuous_scale="RdYlGn",
                        zmin=0,
                        zmax=100,
                        aspect="auto",
                        labels=dict(x="Semana Epi", y="Provincia", color="% Éxito"),
                        title="Tasa de éxito (%) — Provincia × Semana",
                    )
                    fig_hm_ex.update_traces(
                        customdata=piv_n_res.fillna(0).values,
                        hovertemplate="Provincia: %{y}<br>Semana: %{x}<br>Tasa éxito: %{z:.1f}%<br>n con resultado: %{customdata:.0f}<extra></extra>",
                    )
                    fig_hm_ex.update_layout(height=500)
                    st.plotly_chart(fig_hm_ex, use_container_width=True)
                else:
                    st.info("Sin registros con resultado informado para el heatmap de tasa de éxito.")
        else:
            st.info("No hay registros con provincia y semana válidas para los heatmaps.")

# ===========================================================================
# TAB 2: LINAJES, DOMINANCIA, NUEVAS VARIANTES Y SHANNON
# ===========================================================================
with tab_lin:
    if "linaje" not in df_filt.columns:
        st.warning("La columna `linaje` no está presente en el dataset.")
    else:
        st.subheader("Evolución semanal de linajes (Top 8 + Otros)")
        st.caption(
            "Se excluyen 'Sin linaje', 'Sin dato' y fallos de secuenciación del Top 8, "
            "agrupándolos junto al resto de linajes minoritarios dentro de 'Otros'."
        )

        df_lin = df_filt.copy()
        lin_valido_mask = es_texto_informado(df_lin["linaje"], VALORES_SIN_LINAJE)
        top8_linajes = (
            df_lin.loc[lin_valido_mask, "linaje"].value_counts().head(8).index.tolist()
        )
        df_lin["linaje_top"] = np.where(
            df_lin["linaje"].isin(top8_linajes) & lin_valido_mask,
            df_lin["linaje"].astype(str),
            "Otros",
        )

        if {"anio_epi", "semana_epi"}.issubset(df_lin.columns):
            df_sem_lin = df_lin.dropna(subset=["anio_epi", "semana_epi"]).copy()
            df_sem_lin["sem_ord"] = df_sem_lin["anio_epi"].astype(int) * 100 + df_sem_lin["semana_epi"].astype(int)
            df_sem_lin["sem_label"] = (
                df_sem_lin["anio_epi"].astype(int).astype(str)
                + "-SE"
                + df_sem_lin["semana_epi"].astype(int).astype(str).str.zfill(2)
            )
            agg_sem_lin = (
                df_sem_lin.groupby(["sem_ord", "sem_label", "linaje_top"], as_index=False)
                .size()
                .rename(columns={"size": "n"})
                .sort_values("sem_ord")
            )
            orden_sems = agg_sem_lin[["sem_ord", "sem_label"]].drop_duplicates().sort_values("sem_ord")["sem_label"].tolist()
            orden_cats = top8_linajes + ["Otros"]

            fig_stack = px.bar(
                agg_sem_lin,
                x="sem_label",
                y="n",
                color="linaje_top",
                category_orders={"sem_label": orden_sems, "linaje_top": orden_cats},
                color_discrete_sequence=px.colors.qualitative.Set3,
                title="Distribución semanal de linajes (Top 8 + Otros)",
                labels={"sem_label": "Semana Epidemiológica", "n": "Registros", "linaje_top": "Linaje"},
            )
            fig_stack.update_layout(barmode="stack", height=460, xaxis_tickangle=-45)
            st.plotly_chart(fig_stack, use_container_width=True)

        st.markdown("---")
        st.subheader("Mapa de calor: Linaje × Provincia (% dentro de cada provincia)")

        if "provincia" in df_lin.columns:
            df_lp = df_lin[
                es_texto_informado(df_lin["provincia"], VALORES_NO_INFORMADOS)
                & es_texto_informado(df_lin["linaje"], VALORES_SIN_LINAJE)
            ].copy()
            if not df_lp.empty:
                top_hm_lin = df_lp["linaje"].value_counts().head(12).index.tolist()
                df_lp["linaje_hm"] = np.where(df_lp["linaje"].isin(top_hm_lin), df_lp["linaje"].astype(str), "Otros linajes")
                cnt_lp = df_lp.groupby(["provincia", "linaje_hm"], as_index=False).size().rename(columns={"size": "n"})
                tot_p = cnt_lp.groupby("provincia", as_index=False)["n"].sum().rename(columns={"n": "n_prov"})
                cnt_lp = cnt_lp.merge(tot_p, on="provincia", how="left")
                cnt_lp["pct"] = cnt_lp["n"] / cnt_lp["n_prov"] * 100.0

                piv_pct = cnt_lp.pivot(index="linaje_hm", columns="provincia", values="pct").fillna(0)
                piv_n = cnt_lp.pivot(index="linaje_hm", columns="provincia", values="n").fillna(0)

                fig_lp = px.imshow(
                    piv_pct,
                    color_continuous_scale="Viridis",
                    aspect="auto",
                    labels=dict(x="Provincia", y="Linaje", color="% Provincial"),
                    title="Participación (%) de linajes identificados por provincia",
                )
                fig_lp.update_traces(
                    customdata=piv_n.values,
                    hovertemplate="Provincia: %{x}<br>Linaje: %{y}<br>Participación: %{z:.1f}%<br>n: %{customdata:.0f}<extra></extra>",
                )
                fig_lp.update_layout(height=480)
                st.plotly_chart(fig_lp, use_container_width=True)
            else:
                st.info("No hay registros con provincia y linaje identificado para el mapa de calor.")

        st.markdown("---")
        col_dom, col_shan = st.columns(2)

        with col_dom:
            st.subheader("Linaje dominante por provincia")
            if not res_prov_df.empty and "provincia" in res_prov_df.columns:
                df_dom_tab = res_prov_df[
                    es_texto_informado(res_prov_df["provincia"], VALORES_NO_INFORMADOS)
                ].copy()
                # Calcular n absoluto del linaje dominante para transparencia
                valid_lp = df_lin[
                    es_texto_informado(df_lin["provincia"], VALORES_NO_INFORMADOS)
                    & es_texto_informado(df_lin["linaje"], VALORES_SIN_LINAJE)
                ]
                if not valid_lp.empty:
                    cnt_dom = (
                        valid_lp.groupby(["provincia", "linaje"], as_index=False)
                        .size()
                        .rename(columns={"size": "n_linaje_dom", "linaje": "linaje_dominante"})
                    )
                    tot_valid = (
                        valid_lp.groupby("provincia", as_index=False)
                        .size()
                        .rename(columns={"size": "n_con_linaje"})
                    )
                    df_dom_tab = df_dom_tab.merge(cnt_dom, on=["provincia", "linaje_dominante"], how="left")
                    df_dom_tab = df_dom_tab.merge(tot_valid, on="provincia", how="left")
                    df_dom_tab["n_linaje_dom"] = df_dom_tab["n_linaje_dom"].fillna(0).astype(int)
                    df_dom_tab["n_con_linaje"] = df_dom_tab["n_con_linaje"].fillna(0).astype(int)
                else:
                    df_dom_tab["n_linaje_dom"] = 0
                    df_dom_tab["n_con_linaje"] = 0

                cols_dom = ["provincia", "linaje_dominante", "n_linaje_dom", "n_con_linaje", "pct_linaje_dominante"]
                df_dom_show = df_dom_tab[cols_dom].sort_values("n_con_linaje", ascending=False)
                st.dataframe(formatear_tabla_display(df_dom_show), use_container_width=True, hide_index=True)

        with col_shan:
            st.subheader("Diversidad de linajes (Índice de Shannon)")
            st.caption("Calculado solo para provincias con ≥ 2 registros de linaje identificado.")
            if "provincia" in df_lin.columns:
                valid_sh = df_lin[
                    es_texto_informado(df_lin["provincia"], VALORES_NO_INFORMADOS)
                    & es_texto_informado(df_lin["linaje"], VALORES_SIN_LINAJE)
                ]
                if not valid_sh.empty:
                    filas_sh = []
                    for prov_nombre, grp in valid_sh.groupby("provincia"):
                        if len(grp) >= 2:
                            conteos = grp["linaje"].value_counts()
                            filas_sh.append(
                                {
                                    "provincia": prov_nombre,
                                    "n_identificados": int(len(grp)),
                                    "n_linajes": int(len(conteos)),
                                    "shannon_H": round(calcular_shannon(conteos), 3),
                                }
                            )
                    if filas_sh:
                        df_sh = pd.DataFrame(filas_sh).sort_values("shannon_H", ascending=False)
                        fig_sh = px.bar(
                            df_sh.head(15),
                            x="provincia",
                            y="shannon_H",
                            color="shannon_H",
                            color_continuous_scale="Viridis",
                            hover_data=["n_identificados", "n_linajes"],
                            title="Índice de Shannon (H) por provincia (n ≥ 2)",
                        )
                        fig_sh.update_layout(height=360, xaxis_title="", yaxis_title="Shannon (H)")
                        st.plotly_chart(fig_sh, use_container_width=True)
                        st.dataframe(df_sh, use_container_width=True, hide_index=True)
                    else:
                        st.info("Ninguna provincia alcanza ≥ 2 registros con linaje identificado tras el filtro.")

        st.markdown("---")
        st.subheader("Nuevas variantes (últimas 2 semanas respecto de la fecha máxima del dataset)")

        if fecha_max_dataset is not None and "fecha_apertura" in df_raw.columns:
            ventana_inicio = fecha_max_dataset - pd.Timedelta(days=14)
            st.caption(
                f"Referencia: del **{ventana_inicio.strftime('%d/%m/%Y')}** al **{fecha_max_str}** "
                "(últimos 14 días del dataset, nunca fecha del sistema)."
            )

            df_var_base = df_raw[
                df_raw["fecha_apertura"].notna()
                & es_texto_informado(df_raw["linaje"], VALORES_SIN_LINAJE)
            ].copy()

            if prov_sel != "Todas" and "provincia" in df_var_base.columns:
                df_var_base = df_var_base[df_var_base["provincia"].astype(str) == prov_sel]

            if not df_var_base.empty:
                hist_lin = (
                    df_var_base.groupby("linaje", as_index=False)
                    .agg(
                        primera_deteccion=("fecha_apertura", "min"),
                        ultima_deteccion=("fecha_apertura", "max"),
                        n_total=("linaje", "size"),
                    )
                )
                ult_2sem = (
                    df_var_base[df_var_base["fecha_apertura"] >= ventana_inicio]
                    .groupby("linaje", as_index=False)
                    .size()
                    .rename(columns={"size": "n_ultimas_2sem"})
                )
                tabla_var = hist_lin.merge(ult_2sem, on="linaje", how="left")
                tabla_var["n_ultimas_2sem"] = tabla_var["n_ultimas_2sem"].fillna(0).astype(int)
                tabla_var["nueva_en_ult_2sem"] = tabla_var["primera_deteccion"] >= ventana_inicio

                emergentes = tabla_var[tabla_var["nueva_en_ult_2sem"]]
                if not emergentes.empty:
                    st.success(
                        f"🆕 Se detectaron **{len(emergentes)}** linaje(s) con primera aparición en las últimas 2 semanas."
                    )
                else:
                    st.info(
                        "No se registraron linajes con primera aparición histórica en las últimas 2 semanas del dataset."
                    )

                tabla_var["primera_deteccion"] = tabla_var["primera_deteccion"].dt.strftime("%Y-%m-%d")
                tabla_var["ultima_deteccion"] = tabla_var["ultima_deteccion"].dt.strftime("%Y-%m-%d")
                tabla_var = tabla_var.sort_values(
                    ["nueva_en_ult_2sem", "n_ultimas_2sem", "ultima_deteccion"],
                    ascending=[False, False, False],
                )
                st.dataframe(tabla_var, use_container_width=True, hide_index=True)
        else:
            st.info("No hay `fecha_apertura` válida para evaluar nuevas variantes.")

# ===========================================================================
# TAB 3: CALIDAD DEL DATO
# ===========================================================================
with tab_calidad:
    st.subheader("Fallos de secuenciación por provincia y motivo")
    st.caption("Se analizan conjuntamente `resultado_original` y `clasificacion_manual`. Cada porcentaje muestra su denominador (n).")

    df_cal = df_filt.copy()
    df_cal["_con_res"] = con_res_mask
    df_cal["_fallo"] = fallo_mask

    # Motivo de fallo combinando resultado_original y clasificacion_manual
    motivo_res = df_cal["resultado_original"].astype(str) if "resultado_original" in df_cal.columns else "Sin dato"
    motivo_clas = df_cal["clasificacion_manual"].astype(str) if "clasificacion_manual" in df_cal.columns else "Sin dato"
    df_cal["motivo_combinado"] = motivo_res + " | " + motivo_clas

    # Identificar fallos explícitos por exito_secuenciacion == False o clasificacion_manual de fallo/no apta
    es_fallo_clas = pd.Series(False, index=df_cal.index)
    if "clasificacion_manual" in df_cal.columns:
        es_fallo_clas = (
            df_cal["clasificacion_manual"]
            .fillna("")
            .astype(str)
            .str.lower()
            .str.contains("fallo|no apta|no fue posible", regex=True)
        )
    df_fallos = df_cal[df_cal["_fallo"] | es_fallo_clas].copy()

    if not df_fallos.empty:
        c_f1, c_f2 = st.columns(2)
        with c_f1:
            if "provincia" in df_fallos.columns:
                fallos_prov = (
                    df_cal.groupby("provincia", as_index=False)
                    .agg(
                        n_total=("_con_res", "size"),
                        n_con_resultado=("_con_res", "sum"),
                        n_fallos=("_fallo", "sum"),
                    )
                )
                fallos_prov["n_fallos"] = fallos_prov["n_fallos"].astype(int)
                fallos_prov["tasa_fallo_pct"] = np.where(
                    fallos_prov["n_con_resultado"] > 0,
                    fallos_prov["n_fallos"] / fallos_prov["n_con_resultado"] * 100.0,
                    np.nan,
                )
                fallos_prov = fallos_prov[fallos_prov["n_fallos"] > 0].sort_values("n_fallos", ascending=False)
                if not fallos_prov.empty:
                    fig_fp = px.bar(
                        fallos_prov.head(15),
                        x="provincia",
                        y="n_fallos",
                        color="tasa_fallo_pct",
                        color_continuous_scale="Reds",
                        hover_data=["n_con_resultado", "n_total", "tasa_fallo_pct"],
                        title="Fallos de secuenciación por provincia",
                    )
                    fig_fp.update_traces(
                        hovertemplate="Provincia: %{x}<br>Fallos: %{y}<br>n con resultado: %{customdata[0]}<br>n total: %{customdata[1]}<br>Tasa fallo: %{customdata[2]:.1f}%<extra></extra>"
                    )
                    fig_fp.update_layout(height=400, xaxis_title="")
                    st.plotly_chart(fig_fp, use_container_width=True)

        with c_f2:
            motivos_agg = (
                df_fallos.groupby(
                    [c for c in ["resultado_original", "clasificacion_manual"] if c in df_fallos.columns],
                    as_index=False,
                )
                .size()
                .rename(columns={"size": "n_fallos"})
                .sort_values("n_fallos", ascending=False)
            )
            total_fallos_reg = int(motivos_agg["n_fallos"].sum())
            motivos_agg["pct_sobre_fallos"] = (
                motivos_agg["n_fallos"] / total_fallos_reg * 100.0 if total_fallos_reg > 0 else np.nan
            )
            motivos_agg["n_total_fallos"] = total_fallos_reg
            st.markdown(f"**Desglose de motivos de fallo (n total fallos = {total_fallos_reg:,})**")
            st.dataframe(
                motivos_agg.assign(
                    pct_sobre_fallos=motivos_agg["pct_sobre_fallos"].map(
                        lambda v: f"{v:.1f}%" if pd.notna(v) else "Sin dato"
                    )
                ),
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.success("No se registran fallos de secuenciación con los filtros actuales.")

    st.markdown("---")
    st.subheader("Evolución temporal de la tasa de éxito de secuenciación")

    if {"anio_epi", "semana_epi"}.issubset(df_cal.columns):
        df_t_ex = df_cal.dropna(subset=["anio_epi", "semana_epi"]).copy()
        df_t_ex["sem_ord"] = df_t_ex["anio_epi"].astype(int) * 100 + df_t_ex["semana_epi"].astype(int)
        df_t_ex["sem_label"] = (
            df_t_ex["anio_epi"].astype(int).astype(str)
            + "-SE"
            + df_t_ex["semana_epi"].astype(int).astype(str).str.zfill(2)
        )
        res_t_ex = construir_resumen_agrupado(df_t_ex, ["sem_ord", "sem_label"]).sort_values("sem_ord")
        res_t_ex_val = res_t_ex.dropna(subset=["tasa_exito_pct"])

        if not res_t_ex_val.empty:
            fig_t_ex = go.Figure()
            fig_t_ex.add_trace(
                go.Bar(
                    x=res_t_ex_val["sem_label"],
                    y=res_t_ex_val["n_con_resultado"],
                    name="Registros con resultado (n)",
                    marker_color="rgba(148, 163, 184, 0.45)",
                    yaxis="y2",
                )
            )
            fig_t_ex.add_trace(
                go.Scatter(
                    x=res_t_ex_val["sem_label"],
                    y=res_t_ex_val["tasa_exito_pct"],
                    mode="lines+markers",
                    name="Tasa de éxito (%)",
                    line=dict(color="#0ea5e9", width=2.5),
                    customdata=np.stack(
                        [res_t_ex_val["n_exitosos"], res_t_ex_val["n_con_resultado"]], axis=-1
                    ),
                    hovertemplate="Semana: %{x}<br>Tasa éxito: %{y:.1f}%<br>Exitosos: %{customdata[0]:.0f} / %{customdata[1]:.0f}<extra></extra>",
                )
            )
            fig_t_ex.update_layout(
                title="Evolución semanal de tasa de éxito (%) y volumen con resultado (n)",
                yaxis=dict(title="Tasa de éxito (%)", range=[0, 105]),
                yaxis2=dict(title="Registros con resultado (n)", overlaying="y", side="right", showgrid=False),
                xaxis=dict(tickangle=-45),
                height=420,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_t_ex, use_container_width=True)
        else:
            st.info("No hay registros con `resultado_original` informado para trazar la evolución.")

    st.markdown("---")
    st.subheader("Auditoría de completitud de fechas y latencias")
    aud_cols = st.columns(4)
    aud_cols[0].metric("Latencia desde recepción (real)", f"{lat_stats['n_recepcion']:,}")
    aud_cols[1].metric("Respaldo desde estudio (real)", f"{lat_stats['n_estudio_fallback']:,}")
    aud_cols[2].metric("Fechas faltantes (cero artificial ETL)", f"{lat_stats['n_nat_rec']:,}")
    aud_cols[3].metric("Diferencias negativas descartadas", f"{lat_stats['n_neg_rec']:,}")

# ===========================================================================
# TAB 4: CLÍNICA Y VACUNAS (SIN INFERENCIAS CAUSALES)
# ===========================================================================
with tab_clinica:
    st.subheader("Desenlaces clínicos y estado vacunal")

    # Verificar si todas las columnas clave están en False / 0 o faltan
    todas_vacias_clave = True
    for col in CLINICA_CLAVE_5:
        if col in df_filt.columns:
            serie_num = pd.to_numeric(df_filt[col], errors="coerce").fillna(0)
            if (serie_num != 0).any() or df_filt[col].fillna(False).astype(bool).any():
                todas_vacias_clave = False
                break

    if todas_vacias_clave:
        st.info("ℹ️ **Desenlaces clínicos/vacunales: no informado en la fuente**")
    else:
        st.warning("ℹ️ **Informado en la base genómica; no implica causalidad**")
        filas_clin = []
        n_base = len(df_filt)
        for col_name, etiqueta in CLINICA_VACUNA_COLS:
            if col_name not in df_filt.columns:
                filas_clin.append(
                    {
                        "Indicador": etiqueta,
                        "Estado": "Columna ausente",
                        "Conteo (SI)": "Sin dato",
                        "Porcentaje (%)": "Sin dato",
                        "n base": n_base,
                    }
                )
                continue

            # Verificar si en la base completa (df_raw) la columna estuvo alguna vez informada (>0/True)
            tiene_dato_raw = bool(df_raw[col_name].fillna(False).astype(bool).any())
            tiene_dato_filt = bool(df_filt[col_name].fillna(False).astype(bool).any())

            if not tiene_dato_raw:
                filas_clin.append(
                    {
                        "Indicador": etiqueta,
                        "Estado": "No informado en la fuente",
                        "Conteo (SI)": "No informado en la fuente",
                        "Porcentaje (%)": "No informado en la fuente",
                        "n base": n_base,
                    }
                )
            else:
                conteo = int(df_filt[col_name].fillna(False).astype(bool).sum())
                pct = conteo / n_base * 100.0 if n_base > 0 else np.nan
                filas_clin.append(
                    {
                        "Indicador": etiqueta,
                        "Estado": "Informado en la base genómica; no implica causalidad" if tiene_dato_filt else "0 casos en la selección actual",
                        "Conteo (SI)": f"{conteo:,}",
                        "Porcentaje (%)": f"{pct:.1f}% (n={conteo:,}/{n_base:,})" if pd.notna(pct) else "Sin dato",
                        "n base": n_base,
                    }
                )

        st.dataframe(pd.DataFrame(filas_clin), use_container_width=True, hide_index=True)

        if "vacuna_dosis" in df_filt.columns:
            dosis_num = pd.to_numeric(df_filt["vacuna_dosis"], errors="coerce").fillna(0)
            if (dosis_num > 0).any():
                st.markdown("#### Distribución de dosis registradas (`vacuna_dosis`)")
                st.caption("Informado en la base genómica; no implica causalidad")
                dosis_cnt = (
                    dosis_num.astype(int)
                    .value_counts()
                    .sort_index()
                    .reset_index()
                )
                dosis_cnt.columns = ["Dosis", "Registros"]
                dosis_cnt["Porcentaje (%)"] = (dosis_cnt["Registros"] / len(df_filt) * 100.0).round(1)
                fig_dosis = px.bar(
                    dosis_cnt,
                    x="Dosis",
                    y="Registros",
                    text="Registros",
                    color="Registros",
                    color_continuous_scale="Blues",
                    title="Conteo de registros según cantidad de dosis informadas",
                )
                fig_dosis.update_layout(height=340)
                st.plotly_chart(fig_dosis, use_container_width=True)

# ===========================================================================
# TAB 5: EXPORTACIÓN
# ===========================================================================
with tab_export:
    st.subheader("Exportación de resumen por provincia y datos filtrados")

    df_export_resumen = preparar_export_resumen(df_filt, df_denom=df_denom)
    st.markdown("**1. Resumen semanal por provincia (esquema estándar para cruce con `epitools`)**")
    st.caption(f"Columnas exactas: `{', '.join(COLUMNAS_EXPORT_RESUMEN)}`")

    col_e1, col_e2, _ = st.columns([0.25, 0.25, 0.5])
    csv_resumen = df_export_resumen.to_csv(index=False).encode("utf-8-sig")
    col_e1.download_button(
        "📄 Descargar Resumen CSV",
        data=csv_resumen,
        file_name="resumen_genomica_provincia.csv",
        mime="text/csv",
        use_container_width=True,
    )
    xlsx_resumen = dataframe_a_excel_bytes(df_export_resumen)
    col_e2.download_button(
        "🟢 Descargar Resumen Excel",
        data=xlsx_resumen,
        file_name="resumen_genomica_provincia.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    st.dataframe(df_export_resumen.head(100), use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("**2. Datos filtrados completos**")
    csv_full = df_filt.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "📥 Descargar registros filtrados completos (CSV)",
        data=csv_full,
        file_name="base_genomica_filtrada.csv",
        mime="text/csv",
    )
