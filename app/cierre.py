"""Cierre mensual: un Excel listo para entregar con todo lo recibido en el mes."""
from __future__ import annotations

import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

AZUL = PatternFill("solid", fgColor="1F3A5F")
GRIS = PatternFill("solid", fgColor="EEF2F7")
ESTADO = {"ok": "Completo", "observaciones": "Con observaciones", "revision": "En revisión"}


def _encabezado(ws, fila: int, titulos: list[str]) -> None:
    for i, t in enumerate(titulos, 1):
        c = ws.cell(fila, i, t)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = AZUL
        c.alignment = Alignment(wrap_text=True, vertical="center")


def _anchos(ws, anchos: list[int]) -> None:
    for i, w in enumerate(anchos, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w


def _obs(d: dict) -> str:
    return " | ".join(d["errores"] + d["avisos"])


def construir(mes: str, docs: list[dict], vencimientos: list[dict]) -> bytes:
    """mes = 'AAAA-MM'. docs = documentos de ese mes (de más antiguo a más reciente)."""
    wb = Workbook()

    # ---------------- Resumen
    ws = wb.active
    ws.title = "Resumen"
    ws["A1"] = f"Cierre mensual HSE · {mes}"
    ws["A1"].font = Font(bold=True, size=16, color="1F3A5F")
    ws["A2"] = "Generado automáticamente por la Bandeja HSE (datos de demostración)."
    ws["A2"].font = Font(italic=True, color="6B7A8A")
    total = len(docs)
    por_estado = {e: sum(1 for d in docs if d["estado"] == e) for e in ESTADO}
    filas = [("Documentos recibidos", total),
             ("Completos y archivados", por_estado["ok"]),
             ("Con observaciones", por_estado["observaciones"]),
             ("En revisión", por_estado["revision"]),
             ("% completos", round(por_estado["ok"] / total, 3) if total else 0)]
    r = 4
    for k, v in filas:
        ws.cell(r, 1, k).font = Font(bold=True)
        c = ws.cell(r, 2, v)
        if k.startswith("%"):
            c.number_format = "0.0%"
        r += 1

    def tabla(titulo: str, datos: dict, r0: int) -> int:
        ws.cell(r0, 1, titulo).font = Font(bold=True, size=12, color="1F3A5F")
        _encabezado(ws, r0 + 1, ["Categoría", "Cantidad"])
        rr = r0 + 2
        for k, v in sorted(datos.items(), key=lambda x: -x[1]):
            ws.cell(rr, 1, k)
            ws.cell(rr, 2, v)
            rr += 1
        return rr + 1

    por_tipo, por_zona = {}, {}
    for d in docs:
        por_tipo[d["tipo_nombre"]] = por_tipo.get(d["tipo_nombre"], 0) + 1
        if d["zona"]:
            por_zona[d["zona"]] = por_zona.get(d["zona"], 0) + 1
    r = tabla("Por tipo de documento", por_tipo, r + 1)
    r = tabla("Por zona", por_zona, r)

    fallas_veh = sum(1 for d in docs if d["tipo"] == "VEH" and any("falla" in e for e in d["errores"]))
    herr_malas = sum(1 for d in docs if d["tipo"] == "HER" and d["campos"].get("estado") == "MALO")
    ptw_obs = sum(1 for d in docs if d["tipo"] == "PTW" and d["estado"] != "ok")
    ws.cell(r, 1, "Indicadores de atención").font = Font(bold=True, size=12, color="1F3A5F")
    for i, (k, v) in enumerate([("Permisos con observaciones", ptw_obs),
                                ("Chequeos de vehículo con ítems en falla", fallas_veh),
                                ("Herramientas en mal estado", herr_malas)], 1):
        ws.cell(r + i, 1, k)
        ws.cell(r + i, 2, v)
    r += 5
    ws.cell(r, 1, "Vencimientos próximos (30 días)").font = Font(bold=True, size=12, color="1F3A5F")
    _encabezado(ws, r + 1, ["Qué", "Quién", "Vence", "Días"])
    for i, v in enumerate(vencimientos, r + 2):
        ws.cell(i, 1, v["que"]); ws.cell(i, 2, v["quien"]); ws.cell(i, 3, v["vence"]); ws.cell(i, 4, v["dias"])
    ws.column_dimensions["A"].width = 42
    for col in "BCD":
        ws.column_dimensions[col].width = 18

    # ---------------- detalle por tipo
    def hoja(nombre: str, tipo: str, cols: list[tuple[str, callable]], anchos: list[int]):
        w = wb.create_sheet(nombre)
        _encabezado(w, 1, [c[0] for c in cols])
        for d in docs:
            if d["tipo"] == tipo:
                w.append([f(d) for _, f in cols])
        for i, ancho in enumerate(anchos, 1):
            w.column_dimensions[w.cell(1, i).column_letter].width = ancho
        w.freeze_panes = "A2"
        return w

    c = lambda k: (lambda d: d["campos"].get(k) or "")
    hoja("Permisos", "PTW", [
        ("ID", lambda d: d["id"]), ("Fecha", c("fecha")), ("No. permiso", c("numero")), ("Zona", c("zona")),
        ("Tipo de trabajo", c("trabajo")), ("Ejecutor", c("ejecutor")), ("Hora inicio", c("hora_inicio")),
        ("Hora cierre", c("hora_cierre")), ("Subido por", lambda d: d["subido_por"]),
        ("Estado", lambda d: ESTADO[d["estado"]]), ("Observaciones", _obs)],
        [6, 12, 12, 12, 20, 18, 11, 11, 18, 18, 60])
    hoja("Vehículos", "VEH", [
        ("ID", lambda d: d["id"]), ("Fecha", c("fecha")), ("Placa", c("placa")), ("Zona", c("zona")),
        ("Conductor", c("conductor")), ("SOAT vence", c("soat_vence")), ("Tecnomecánica vence", c("tecno_vence")),
        ("Estado", lambda d: ESTADO[d["estado"]]), ("Observaciones", _obs)],
        [6, 12, 10, 12, 18, 12, 18, 18, 60])
    hoja("Herramientas", "HER", [
        ("ID", lambda d: d["id"]), ("Fecha", c("fecha")), ("Equipo", c("equipo")), ("Código", c("codigo")),
        ("Zona", c("zona")), ("Inspector", c("inspector")), ("Estado equipo", c("estado")),
        ("Próxima inspección", c("proxima_inspeccion")), ("Estado registro", lambda d: ESTADO[d["estado"]]),
        ("Observaciones", _obs)],
        [6, 12, 18, 10, 12, 18, 14, 18, 18, 60])
    hoja("Aptitud (solo datos)", "SAL", [
        ("ID", lambda d: d["id"]), ("Nombre", c("nombre")), ("Concepto", c("concepto")),
        ("Vigente hasta", c("vigente_hasta")), ("Observaciones", _obs)], [6, 24, 14, 14, 60])

    # ---------------- pendientes
    w = wb.create_sheet("Pendientes")
    _encabezado(w, 1, ["ID", "Tipo", "Subido por", "Zona", "Estado", "Qué hay que atender"])
    for d in docs:
        if d["estado"] != "ok":
            w.append([d["id"], d["tipo_nombre"], d["subido_por"], d["zona"], ESTADO[d["estado"]], _obs(d)])
    for i, ancho in enumerate([6, 26, 18, 12, 18, 80], 1):
        w.column_dimensions[w.cell(1, i).column_letter].width = ancho
    w.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
