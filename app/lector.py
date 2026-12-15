"""Lectura de documentos: OCR, clasificación y extracción de campos.

En esta demo se usa Tesseract (gratis, local) sobre formatos IMPRESOS.
Para letra manuscrita en producción se cambiaría solo la función `ocr()`
por un servicio de lectura de formularios (p. ej. Azure Document Intelligence).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps

try:  # fotos HEIC de iPhone
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover
    pass

TIPOS = {
    "PTW": "Permiso de trabajo",
    "VEH": "Chequeo de vehículo",
    "HER": "Inspección de herramienta",
    "SAL": "Concepto de salud",
    "EPP": "Entrega de dotación y EPP",
}

# campos obligatorios por tipo (si faltan muchos, el documento va a revisión)
REQUERIDOS = {
    "PTW": ["numero", "fecha", "zona", "trabajo", "ejecutor", "hora_inicio", "hora_cierre",
            "firma_ejecutor", "firma_supervisor", "cierre"],
    "VEH": ["placa", "fecha", "zona", "conductor", "frenos", "luces", "llantas",
            "extintor", "cinturones", "firma_conductor"],
    "HER": ["equipo", "codigo", "fecha", "zona", "inspector", "estado", "firma_inspector"],
    "SAL": ["nombre", "concepto", "vigente_hasta"],
    "EPP": ["fecha"],
}

PALABRAS = {
    "PTW": ["permiso de trabajo", "ejecutor", "supervisor", "cierre del permiso", "tipo de trabajo"],
    "VEH": ["chequeo de vehiculo", "placa", "conductor", "frenos", "llantas", "soat"],
    "HER": ["inspeccion de herramienta", "equipo", "codigo", "inspector", "proxima inspeccion"],
    "SAL": ["concepto de aptitud", "apto", "vigente hasta", "aptitud"],
    "EPP": ["control de entrega", "dotacion", "epp", "elementos de proteccion", "entrega de dotacion"],
}

# etiquetas (sin acentos, minúsculas) -> campo
ETIQUETAS = {
    "PTW": {
        "numero": ["no. permiso", "no permiso", "numero de permiso", "permiso no"],
        "fecha": ["fecha"],
        "zona": ["zona"],
        "trabajo": ["tipo de trabajo"],
        "ejecutor": ["ejecutor"],
        "hora_inicio": ["hora inicio", "hora de inicio"],
        "hora_cierre": ["hora cierre", "hora de cierre"],
        "firma_ejecutor": ["firma ejecutor"],
        "firma_supervisor": ["firma supervisor"],
        "cierre": ["cierre del permiso"],
    },
    "VEH": {
        "placa": ["placa"],
        "fecha": ["fecha"],
        "zona": ["zona"],
        "conductor": ["conductor"],
        "frenos": ["frenos"],
        "luces": ["luces"],
        "llantas": ["llantas"],
        "extintor": ["extintor"],
        "cinturones": ["cinturones"],
        "firma_conductor": ["firma conductor"],
        "soat_vence": ["soat vence", "soat vigente hasta"],
        "tecno_vence": ["tecnomecanica vence", "revision tecnomecanica vence"],
    },
    "HER": {
        "equipo": ["equipo"],
        "codigo": ["codigo"],
        "fecha": ["fecha"],
        "zona": ["zona"],
        "inspector": ["inspector"],
        "estado": ["estado"],
        "proxima_inspeccion": ["proxima inspeccion"],
        "firma_inspector": ["firma inspector"],
    },
    "SAL": {
        "nombre": ["nombre"],
        "concepto": ["concepto"],
        "vigente_hasta": ["vigente hasta"],
    },
    # Planilla de varias filas: se archiva por título; solo se intenta leer fecha, zona y responsable.
    "EPP": {
        "fecha": ["fecha"],
        "zona": ["zona", "area"],
        "responsable": ["responsable", "entregado por"],
    },
}

CAMPOS_SI_NO = {"firma_ejecutor", "firma_supervisor", "cierre", "firma_conductor", "firma_inspector"}
CAMPOS_OK = {"frenos", "luces", "llantas", "extintor", "cinturones"}
CAMPOS_FECHA = {"fecha", "soat_vence", "tecno_vence", "proxima_inspeccion", "vigente_hasta"}
CAMPOS_HORA = {"hora_inicio", "hora_cierre"}


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def ocr(ruta: Path, giro: int = 0) -> str:
    img = Image.open(ruta)
    img = ImageOps.exif_transpose(img).convert("L")
    if giro:
        img = img.rotate(giro, expand=True)
    if img.width < 1400:  # fotos pequeñas: se amplían para leer mejor
        k = 1400 / img.width
        img = img.resize((int(img.width * k), int(img.height * k)))
    img = ImageOps.autocontrast(img)
    return pytesseract.image_to_string(img, lang="spa", config="--psm 6")


def clasificar(texto: str) -> str | None:
    t = sin_acentos(texto).lower()
    mejor, puntos = None, 0
    for tipo, palabras in PALABRAS.items():
        p = sum(1 for w in palabras if w in t)
        if p > puntos:
            mejor, puntos = tipo, p
    return mejor if puntos >= 2 else None


def _valor(lineas: list[tuple[str, str]], etiquetas: list[str]) -> str | None:
    # 1.ª pasada: con ":" (evita confundir el título "CONCEPTO DE APTITUD" con el campo "Concepto:");
    # 2.ª pasada: sin ":" por si el OCR lo perdió.
    for separador in (r"[:;]", r"[:;.\-]?"):
        for norm, orig in lineas:
            for e in etiquetas:
                m = re.match(rf"^\W*{re.escape(e)}\s*{separador}\s*(.*)$", norm)
                if m:
                    v = orig[len(norm) - len(m.group(1)):].strip(" |_.\t") if m.group(1) else ""
                    if v:
                        return v
    return None


def _fecha(v: str | None) -> str | None:
    if not v:
        return None
    m = re.search(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})", v)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    except ValueError:
        return None


def _hora(v: str | None) -> str | None:
    if not v:
        return None
    m = re.search(r"(\d{1,2})\s*[:.]\s*(\d{2})", v)
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return None
    return f"{int(m[1]):02d}:{m[2]}"


def extraer(tipo: str, texto: str) -> dict:
    lineas = [(sin_acentos(l).lower(), l) for l in texto.splitlines() if l.strip()]
    campos: dict[str, str | None] = {}
    for campo, etiquetas in ETIQUETAS[tipo].items():
        v = _valor(lineas, etiquetas)
        if campo in CAMPOS_SI_NO:
            u = sin_acentos(v or "").upper()
            v = "SI" if u.startswith("S") else "NO" if u.startswith("N") else None
        elif campo in CAMPOS_OK:
            u = sin_acentos(v or "").upper()
            v = "FALLA" if ("FALL" in u or "MAL" in u) else "OK" if ("OK" in u or "BIEN" in u or "BUEN" in u) else None
        elif campo in CAMPOS_FECHA:
            v = _fecha(v)
        elif campo in CAMPOS_HORA:
            v = _hora(v)
        elif campo == "numero":
            m = re.search(r"\d{2,}", v or "")
            v = m.group(0) if m else None
        elif campo == "placa":
            m = re.search(r"([A-Z]{3})\s*-?\s*(\d{2,3}[A-Z]?)", (v or "").upper())
            v = f"{m[1]}{m[2]}" if m else None
        elif campo == "zona":
            v = re.sub(r"\s+", "-", v.upper()) if v else None
        elif campo == "estado" and tipo == "HER":
            u = sin_acentos(v or "").upper()
            v = "MALO" if ("MAL" in u or "FALL" in u) else "BUENO" if "BUEN" in u else None
        elif campo == "concepto":
            u = sin_acentos(v or "").upper()
            v = "NO APTO" if re.search(r"\bNO\s*APTO", u) else "APTO" if "APTO" in u else None
        campos[campo] = v
    return campos


def confianza(tipo: str, campos: dict) -> float:
    if tipo == "EPP":  # planilla en tabla: basta con reconocer el formato
        return 1.0
    req = REQUERIDOS[tipo]
    return sum(1 for c in req if campos.get(c)) / len(req)


def leer(ruta: Path) -> dict:
    """OCR + clasificación + extracción. Devuelve tipo, campos, confianza y texto."""
    texto = ocr(ruta)
    tipo = clasificar(texto)
    if tipo is None:  # el papel pudo salir de lado: se prueba girado
        for giro in (90, 270):
            t2 = ocr(ruta, giro)
            tipo2 = clasificar(t2)
            if tipo2:
                texto, tipo = t2, tipo2
                break
    if tipo is None:
        return {"tipo": None, "campos": {}, "confianza": 0.0, "texto": texto}
    campos = extraer(tipo, texto)
    return {"tipo": tipo, "campos": campos, "confianza": confianza(tipo, campos), "texto": texto}
