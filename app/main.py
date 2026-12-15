"""API y páginas de la Bandeja HSE (demo)."""
from __future__ import annotations

import io
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import qrcode
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from . import cierre, demo_docs, lector, servicio

ESTATICO = Path(__file__).parent / "static"
MAX_BYTES = 15 * 1024 * 1024


@asynccontextmanager
async def vida(app: FastAPI):
    demo_docs.generar()
    demo_docs.sembrar()
    yield


app = FastAPI(title="Bandeja HSE (demo)", lifespan=vida)


def _limpio(nombre: str) -> str:
    n = " ".join((nombre or "").split())[:60]
    return n or "Sin nombre"


def _respuesta_trabajador(d: dict) -> dict:
    if d["estado"] == "revision":
        mensaje, nivel = "Recibido. No pude leer bien el documento; HSE lo revisará. Si puedes, vuelve a tomar la foto con más luz y de frente.", "aviso"
    elif d["errores"]:
        mensaje, nivel = "Recibido, pero hay que corregir antes de entregar el papel:", "error"
    else:
        mensaje, nivel = "Recibido y registrado ✅", "ok"
    return {"id": d["id"], "estado": d["estado"], "nivel": nivel, "mensaje": mensaje,
            "tipo": d["tipo_nombre"], "errores": d["errores"], "archivo": d["nombre_archivo"]}


@app.get("/")
def raiz():
    return RedirectResponse("/panel")


@app.get("/panel")
def panel():
    return FileResponse(ESTATICO / "panel.html")


@app.get("/subir")
def subir_pagina():
    return FileResponse(ESTATICO / "subir.html")


@app.get("/demo")
def demo_pagina():
    return FileResponse(ESTATICO / "demo.html")


@app.post("/api/subir")
def subir(archivo: UploadFile = File(...), nombre: str = Form("")):
    datos = archivo.file.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise HTTPException(413, "La foto pesa demasiado (máx. 15 MB).")
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "subida"
        ruta.write_bytes(datos)
        try:
            from PIL import Image
            Image.open(ruta).verify()
        except Exception:
            raise HTTPException(400, "El archivo no es una imagen válida.")
        d = servicio.procesar(ruta, _limpio(nombre))
    return _respuesta_trabajador(d)


@app.get("/api/muestras")
def muestras():
    return [{"id": k, "titulo": t, "quien": q} for k, (t, q) in demo_docs.CATALOGO.items()]


@app.get("/muestras/{mid}.jpg")
def muestra_img(mid: str):
    ruta = servicio.RAIZ / "muestras" / f"{mid}.jpg"
    if mid not in demo_docs.CATALOGO or not ruta.exists():
        raise HTTPException(404)
    return FileResponse(ruta)


@app.post("/api/muestras/{mid}/subir")
def subir_muestra(mid: str, nombre: str = Body("", embed=True)):
    ruta = servicio.RAIZ / "muestras" / f"{mid}.jpg"
    if mid not in demo_docs.CATALOGO or not ruta.exists():
        raise HTTPException(404)
    quien = _limpio(nombre) if nombre else demo_docs.CATALOGO[mid][1]
    return _respuesta_trabajador(servicio.procesar(ruta, quien))


@app.post("/api/reiniciar")
def reiniciar():
    """Borra lo subido durante la demo (deja el histórico de ejemplo)."""
    con = servicio.conectar()
    try:
        con.execute("DELETE FROM documentos WHERE semilla=0")
        con.commit()
    finally:
        con.close()
    for sub in ("archivo", "revision"):
        shutil.rmtree(servicio.RAIZ / sub, ignore_errors=True)
    return {"ok": True}


@app.get("/api/documentos")
def documentos(desde: int = 0, q: str = "", tipo: str = "", estado: str = "", zona: str = ""):
    docs = servicio.listar(desde, q, tipo, estado, zona)
    for d in docs:
        d.pop("texto_ocr", None)
    return docs


@app.get("/api/documentos/{doc_id}")
def documento(doc_id: int):
    d = servicio.obtener(doc_id)
    if not d:
        raise HTTPException(404)
    return d


@app.get("/api/documentos/{doc_id}/imagen")
def documento_imagen(doc_id: int):
    d = servicio.obtener(doc_id)
    if not d or not d["tiene_imagen"]:
        raise HTTPException(404, "Sin imagen")
    return FileResponse(servicio.RAIZ / d["archivo"], media_type="image/jpeg")


@app.patch("/api/documentos/{doc_id}")
def corregir(doc_id: int, cuerpo: dict = Body(...)):
    d = servicio.revalidar(doc_id, dict(cuerpo.get("campos") or {}), bool(cuerpo.get("aprobar")))
    if not d:
        raise HTTPException(404)
    d.pop("texto_ocr", None)
    return d


@app.get("/api/resumen")
def resumen():
    return servicio.resumen()


@app.get("/api/tipos")
def tipos():
    return {"tipos": lector.TIPOS, "campos": {t: list(c) for t, c in lector.ETIQUETAS.items()}}


@app.get("/api/registro.xlsx")
def registro_xlsx():
    wb = Workbook()
    ws = wb.active
    ws.title = "Registro HSE"
    ws.append(["ID", "Subido (fecha-hora)", "Subido por", "Tipo", "Estado", "Zona", "Fecha del documento",
               "Número / placa / código", "Datos leídos", "Observaciones", "Archivo"])
    for d in reversed(servicio.listar(limite=100000)):
        datos = "; ".join(f"{k}={v}" for k, v in d["campos"].items() if v)
        ws.append([d["id"], d["creado"].replace("T", " "), d["subido_por"], d["tipo_nombre"], d["estado"], d["zona"],
                   d["fecha_doc"], d["clave"], datos, " | ".join(d["errores"] + d["avisos"]), d["nombre_archivo"]])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3A5F")
    for letra, w in zip("ABCDEFGHIJK", (6, 19, 18, 24, 14, 12, 14, 18, 70, 70, 36)):
        ws.column_dimensions[letra].width = w
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="registro_hse.xlsx"'})


@app.get("/api/meses")
def meses():
    return servicio.meses()


@app.get("/api/cierre.xlsx")
def cierre_xlsx(mes: str = ""):
    import re
    from datetime import date
    mes = mes or date.today().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-\d{2}", mes):
        raise HTTPException(400, "Mes inválido (usa AAAA-MM).")
    docs = servicio.del_mes(mes)
    if not docs:
        raise HTTPException(404, "No hay documentos en ese mes.")
    datos = cierre.construir(mes, docs, servicio.resumen()["vencimientos"])
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="cierre_hse_{mes}.xlsx"'})


@app.get("/api/qr.png")
def qr(request: Request, url: str = ""):
    destino = url or str(request.base_url).rstrip("/") + "/subir"
    img = qrcode.make(destino, box_size=12, border=2)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png")


app.mount("/static", StaticFiles(directory=ESTATICO), name="static")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(ESTATICO / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def sw():
    return FileResponse(ESTATICO / "sw.js", media_type="application/javascript")
