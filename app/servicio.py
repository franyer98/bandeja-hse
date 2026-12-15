"""Base de datos (SQLite), archivado y flujo completo de un documento subido."""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import unicodedata
import uuid
from datetime import date, datetime
from pathlib import Path

from . import lector, reglas

RAIZ = Path(os.environ.get("HSE_DATA", Path(__file__).resolve().parent.parent / "datos"))
DB = RAIZ / "bandeja.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    creado TEXT NOT NULL,
    subido_por TEXT NOT NULL,
    tipo TEXT,
    estado TEXT NOT NULL,
    campos TEXT NOT NULL DEFAULT '{}',
    errores TEXT NOT NULL DEFAULT '[]',
    avisos TEXT NOT NULL DEFAULT '[]',
    archivo TEXT NOT NULL DEFAULT '',
    nombre_archivo TEXT NOT NULL DEFAULT '',
    texto_ocr TEXT NOT NULL DEFAULT '',
    confianza REAL NOT NULL DEFAULT 0,
    zona TEXT NOT NULL DEFAULT '',
    fecha_doc TEXT NOT NULL DEFAULT '',
    clave TEXT NOT NULL DEFAULT '',
    semilla INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_doc_tipo_clave ON documentos(tipo, clave);
"""


def conectar() -> sqlite3.Connection:
    RAIZ.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    return con


def _doc(r: sqlite3.Row) -> dict:
    d = dict(r)
    for k in ("campos", "errores", "avisos"):
        d[k] = json.loads(d[k])
    d["tipo_nombre"] = lector.TIPOS.get(d["tipo"], "Documento no legible")
    d["tiene_imagen"] = bool(d["archivo"]) and (RAIZ / d["archivo"]).exists()
    return d


def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _apellido(campos: dict) -> str:
    nombre = campos.get("ejecutor") or campos.get("conductor") or campos.get("inspector") or campos.get("responsable") or campos.get("nombre") or "X"
    partes = [p for p in re.split(r"\s+", _sin_acentos(nombre).strip()) if p]
    return re.sub(r"[^A-Za-z]", "", partes[-1] if partes else "X") or "X"


def clave_de(tipo: str | None, campos: dict) -> str:
    if tipo == "PTW":
        return str(campos.get("numero") or "")
    if tipo == "VEH":
        return str(campos.get("placa") or "")
    if tipo == "HER":
        return str(campos.get("codigo") or "")
    if tipo == "SAL":
        return _sin_acentos(str(campos.get("nombre") or "")).lower()
    return ""


def nombre_estandar(tipo: str, campos: dict, doc_id: int, ext: str) -> str:
    fecha = campos.get("fecha") or campos.get("vigente_hasta") or date.today().isoformat()
    zona = re.sub(r"[^A-Za-z0-9]", "", campos.get("zona") or "SINZONA")
    return f"{fecha}_{tipo}_{zona}_{_apellido(campos)}_{doc_id}{ext}"


def ruta_archivo(tipo: str, campos: dict, nombre: str) -> Path:
    fecha = campos.get("fecha") or date.today().isoformat()
    zona = re.sub(r"[^A-Za-z0-9]", "", campos.get("zona") or "SINZONA")
    return Path("archivo") / tipo / fecha[:7] / zona / nombre


def procesar(ruta_origen: Path, subido_por: str, hoy: date | None = None) -> dict:
    """Flujo completo: leer → validar → archivar → registrar. Devuelve el documento."""
    hoy = hoy or date.today()
    lectura = lector.leer(ruta_origen)
    tipo, campos = lectura["tipo"], lectura["campos"]
    # Privacidad: del concepto de salud solo se conservan nombre, concepto y vigencia.
    texto = "" if tipo == "SAL" else lectura["texto"]

    con = conectar()
    try:
        dup = None
        clave = clave_de(tipo, campos)
        if tipo == "PTW" and clave:
            r = con.execute("SELECT id FROM documentos WHERE tipo='PTW' AND clave=?", (clave,)).fetchone()
            dup = r["id"] if r else None
        val = reglas.validar(tipo, campos, lectura["confianza"], hoy, dup)

        cur = con.execute(
            "INSERT INTO documentos (creado, subido_por, tipo, estado, campos, errores, avisos, texto_ocr,"
            " confianza, zona, fecha_doc, clave) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), subido_por, tipo, val["estado"],
             json.dumps(campos, ensure_ascii=False), json.dumps(val["errores"], ensure_ascii=False),
             json.dumps(val["avisos"], ensure_ascii=False), texto, lectura["confianza"],
             campos.get("zona") or "", campos.get("fecha") or "", clave),
        )
        doc_id = cur.lastrowid
        ext = ".jpg"
        if val["estado"] == "revision":
            nombre = f"{doc_id}_por_revisar{ext}"
            rel = Path("revision") / nombre
        else:
            nombre = nombre_estandar(tipo, campos, doc_id, ext)
            rel = ruta_archivo(tipo, campos, nombre)
        if tipo == "SAL":
            # Privacidad: del concepto de salud NO se guarda la imagen, solo apto/no apto y vigencia.
            nombre, rel = f"{hoy.isoformat()}_SAL_{_apellido(campos)}_{doc_id} (solo datos)", Path("")
        else:
            destino = RAIZ / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            _guardar_jpg(ruta_origen, destino)
        con.execute("UPDATE documentos SET archivo=?, nombre_archivo=? WHERE id=?",
                    (str(rel) if str(rel) != "." else "", nombre, doc_id))
        con.commit()
        return _doc(con.execute("SELECT * FROM documentos WHERE id=?", (doc_id,)).fetchone())
    finally:
        con.close()


def _guardar_jpg(origen: Path, destino: Path) -> None:
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(origen)).convert("RGB")
    img.thumbnail((2000, 2800))
    img.save(destino, "JPEG", quality=85)


def revalidar(doc_id: int, campos_nuevos: dict, aprobar: bool, hoy: date | None = None) -> dict | None:
    """HSE corrige campos (o aprueba) un documento en revisión; se reclasifica y se archiva."""
    hoy = hoy or date.today()
    con = conectar()
    try:
        r = con.execute("SELECT * FROM documentos WHERE id=?", (doc_id,)).fetchone()
        if not r:
            return None
        d = _doc(r)
        tipo = campos_nuevos.pop("_tipo", None) or d["tipo"]
        campos = {**d["campos"], **{k: (v or None) for k, v in campos_nuevos.items()}}
        if tipo and tipo not in lector.TIPOS:
            tipo = d["tipo"]
        conf = 1.0 if aprobar else lector.confianza(tipo, campos) if tipo else 0.0
        val = reglas.validar(tipo, campos, conf, hoy)
        if aprobar and val["estado"] == "revision":
            val["estado"] = "ok"
        clave = clave_de(tipo, campos)
        rel, nombre = d["archivo"], d["nombre_archivo"]
        if val["estado"] != "revision" and tipo and d["archivo"].startswith("revision"):
            nombre = nombre_estandar(tipo, campos, doc_id, ".jpg")
            nuevo = ruta_archivo(tipo, campos, nombre)
            (RAIZ / nuevo).parent.mkdir(parents=True, exist_ok=True)
            if (RAIZ / d["archivo"]).exists():
                shutil.move(RAIZ / d["archivo"], RAIZ / nuevo)
            rel = str(nuevo)
        con.execute(
            "UPDATE documentos SET tipo=?, estado=?, campos=?, errores=?, avisos=?, confianza=?, zona=?,"
            " fecha_doc=?, clave=?, archivo=?, nombre_archivo=? WHERE id=?",
            (tipo, val["estado"], json.dumps(campos, ensure_ascii=False),
             json.dumps(val["errores"], ensure_ascii=False), json.dumps(val["avisos"], ensure_ascii=False),
             conf, campos.get("zona") or "", campos.get("fecha") or "", clave, str(rel), nombre, doc_id),
        )
        con.commit()
        return _doc(con.execute("SELECT * FROM documentos WHERE id=?", (doc_id,)).fetchone())
    finally:
        con.close()


def listar(desde_id: int = 0, q: str = "", tipo: str = "", estado: str = "", zona: str = "",
           limite: int = 300) -> list[dict]:
    sql, args = "SELECT * FROM documentos WHERE id>?", [desde_id]
    if tipo:
        sql += " AND tipo=?"; args.append(tipo)
    if estado:
        sql += " AND estado=?"; args.append(estado)
    if zona:
        sql += " AND zona=?"; args.append(zona)
    if q:
        sql += " AND (subido_por LIKE ? OR campos LIKE ? OR clave LIKE ?)"
        args += [f"%{q}%"] * 3
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limite)
    con = conectar()
    try:
        return [_doc(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def obtener(doc_id: int) -> dict | None:
    con = conectar()
    try:
        r = con.execute("SELECT * FROM documentos WHERE id=?", (doc_id,)).fetchone()
        return _doc(r) if r else None
    finally:
        con.close()


def resumen(hoy: date | None = None) -> dict:
    hoy = hoy or date.today()
    docs = listar(limite=100000)
    total = len(docs)
    por_estado = {e: sum(1 for d in docs if d["estado"] == e) for e in ("ok", "observaciones", "revision")}
    por_tipo, por_zona = {}, {}
    for d in docs:
        por_tipo[d["tipo_nombre"]] = por_tipo.get(d["tipo_nombre"], 0) + 1
        if d["zona"]:
            por_zona[d["zona"]] = por_zona.get(d["zona"], 0) + 1
    # vencimientos: el registro más reciente de cada vehículo / herramienta / persona
    ultimos: dict[tuple, dict] = {}
    for d in docs:  # ya vienen del más reciente al más antiguo
        t = d["tipo"]
        if t in ("VEH", "HER", "SAL"):
            llaves = [("VEH", "placa", "soat_vence", "SOAT"), ("VEH", "placa", "tecno_vence", "Tecnomecánica")] if t == "VEH" else \
                     [("HER", "codigo", "proxima_inspeccion", "Inspección")] if t == "HER" else \
                     [("SAL", "nombre", "vigente_hasta", "Concepto de aptitud")]
            for _, kclave, kfecha, etiqueta in llaves:
                ident = d["campos"].get(kclave)
                f = d["campos"].get(kfecha)
                if ident and f and (t, ident, etiqueta) not in ultimos:
                    ultimos[(t, ident, etiqueta)] = {"que": etiqueta, "quien": ident, "vence": f, "doc": d["id"],
                                                     "tipo": d["tipo_nombre"]}
    venc = []
    for v in ultimos.values():
        dias = (datetime.strptime(v["vence"], "%Y-%m-%d").date() - hoy).days
        if dias <= reglas.DIAS_AVISO:
            venc.append({**v, "dias": dias})
    venc.sort(key=lambda x: x["dias"])
    return {"total": total, "por_estado": por_estado, "por_tipo": por_tipo,
            "por_zona": dict(sorted(por_zona.items())), "vencimientos": venc,
            "ultimo_id": docs[0]["id"] if docs else 0}


def meses() -> list[str]:
    """Meses (AAAA-MM) que tienen documentos, del más reciente al más antiguo."""
    con = conectar()
    try:
        return [r["m"] for r in con.execute(
            "SELECT DISTINCT substr(creado,1,7) m FROM documentos ORDER BY m DESC")]
    finally:
        con.close()


def del_mes(mes: str) -> list[dict]:
    """Documentos creados en el mes AAAA-MM, de más antiguo a más reciente."""
    con = conectar()
    try:
        return [_doc(r) for r in con.execute(
            "SELECT * FROM documentos WHERE substr(creado,1,7)=? ORDER BY id", (mes,))]
    finally:
        con.close()
