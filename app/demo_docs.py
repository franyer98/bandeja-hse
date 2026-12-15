"""Documentos de muestra 100 % ficticios y semilla del histórico (solo para la demo)."""
from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import servicio

FUENTES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
FUENTES_B = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]


def _fuente(rutas, tam):
    for r in rutas:
        if Path(r).exists():
            return ImageFont.truetype(r, tam)
    return ImageFont.load_default()


def dibujar(titulo: str, filas: list[tuple[str, str]], destino: Path, pie: str = "") -> None:
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 150], fill=(31, 58, 95))
    d.text((60, 30), "EMPRESA DEMO S.A.S. · HSE", font=_fuente(FUENTES, 28), fill="white")
    d.text((60, 78), titulo, font=_fuente(FUENTES_B, 44), fill="white")
    y = 220
    f, fb = _fuente(FUENTES, 34), _fuente(FUENTES_B, 34)
    for etiqueta, valor in filas:
        d.text((70, y), f"{etiqueta}:", font=fb, fill="black")
        d.text((70 + 20 + int(fb.getlength(f"{etiqueta}:")), y), valor, font=f, fill="black")
        d.line([(60, y + 58), (W - 60, y + 58)], fill=(210, 210, 210), width=2)
        y += 82
    d.text((60, H - 90), pie or "Documento FICTICIO de demostración. Datos inventados.", font=_fuente(FUENTES, 24), fill=(120, 120, 120))
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=92)


def muestras(hoy: date | None = None) -> dict[str, dict]:
    hoy = hoy or date.today()
    iso = lambda dias: (hoy + timedelta(days=dias)).isoformat()
    ptw = lambda num, ejec, fi="07:30", fc="11:45", fs="SI", ci="SI", fe="SI", trabajo="Trabajo en alturas", zona="CPF-1": [
        ("TIPO", "PERMISO DE TRABAJO"), ("No. Permiso", num), ("Fecha", hoy.isoformat()), ("Zona", zona),
        ("Tipo de trabajo", trabajo), ("Ejecutor", ejec), ("Hora inicio", fi), ("Hora cierre", fc),
        ("Firma ejecutor", fe), ("Firma supervisor", fs), ("Cierre del permiso", ci)]
    veh = lambda placa, cond, llantas="OK", soat=200, zona="CPF-2": [
        ("TIPO", "CHEQUEO DE VEHICULO"), ("Placa", placa), ("Fecha", hoy.isoformat()), ("Zona", zona),
        ("Conductor", cond), ("Frenos", "OK"), ("Luces", "OK"), ("Llantas", llantas), ("Extintor", "OK"),
        ("Cinturones", "OK"), ("Firma conductor", "SI"), ("SOAT vence", iso(soat)),
        ("Tecnomecanica vence", iso(300))]
    her = lambda equipo, cod, insp, estado="BUENO", prox=60: [
        ("TIPO", "INSPECCION DE HERRAMIENTA"), ("Equipo", equipo), ("Codigo", cod), ("Fecha", hoy.isoformat()),
        ("Zona", "CPF-1"), ("Inspector", insp), ("Estado", estado), ("Proxima inspeccion", iso(prox)),
        ("Firma inspector", "SI")]
    sal = lambda nombre, concepto="APTO", dias=20: [
        ("TIPO", "CONCEPTO DE APTITUD"), ("Nombre", nombre), ("Concepto", concepto), ("Vigente hasta", iso(dias)),
        ("Observaciones", "contenido reservado, no se procesa")]
    epp = lambda resp: [
        ("TIPO", "CONTROL DE ENTREGA DE DOTACION Y EPP"), ("Fecha", hoy.isoformat()), ("Zona", "CPF-1"),
        ("Responsable", resp), ("Elementos", "Casco, gafas, guantes, botas"), ("Firma trabajador", "SI")]
    return {
        "permiso_ok": {"titulo": "Permiso de trabajo completo", "quien": "Carlos Pérez", "filas": ptw("0231", "Carlos Pérez"), "pie": ""},
        "permiso_sin_firma": {"titulo": "Permiso sin firma del supervisor", "quien": "Ana Rojas", "filas": ptw("0232", "Ana Rojas", fs="NO", trabajo="Izaje de cargas", zona="CPF-2"), "pie": ""},
        "permiso_hora_mal": {"titulo": "Permiso con hora de cierre errada", "quien": "Luis Gómez", "filas": ptw("0233", "Luis Gómez", fi="09:00", fc="08:15", trabajo="Soldadura"), "pie": ""},
        "permiso_repetido": {"titulo": "Permiso ya registrado (duplicado)", "quien": "Carlos Pérez", "filas": ptw("0231", "Carlos Pérez"), "pie": ""},
        "vehiculo_ok": {"titulo": "Chequeo de vehículo sin novedad", "quien": "Mario Vega", "filas": veh("ABC123", "Mario Vega"), "pie": ""},
        "vehiculo_falla": {"titulo": "Vehículo con llantas en falla y SOAT por vencer", "quien": "Sofía Ríos", "filas": veh("XYZ789", "Sofía Ríos", llantas="FALLA", soat=12), "pie": ""},
        "herramienta_ok": {"titulo": "Herramienta en buen estado", "quien": "Pedro Mora", "filas": her("Taladro", "HT-045", "Pedro Mora"), "pie": ""},
        "herramienta_mala": {"titulo": "Herramienta en mal estado", "quien": "Pedro Mora", "filas": her("Esmeril", "HT-112", "Pedro Mora", estado="MALO", prox=5), "pie": ""},
        "epp_ok": {"titulo": "Planilla de entrega de dotación y EPP", "quien": "Diego Castro", "filas": epp("Marta Silva"), "pie": ""},
        "salud_apto": {"titulo": "Concepto de aptitud (solo se guarda lo necesario)", "quien": "Laura Díaz", "filas": sal("Laura Díaz"), "pie": ""},
    }


def generar(hoy: date | None = None) -> Path:
    carpeta = servicio.RAIZ / "muestras"
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, m in muestras(hoy).items():
        dibujar(m["filas"][0][1], m["filas"][1:], carpeta / f"{nombre}.jpg", m["pie"])
    # foto borrosa y torcida: debe terminar en la cola de revisión
    src = Image.open(carpeta / "permiso_ok.jpg").convert("RGB")
    src = src.rotate(7, expand=True, fillcolor=(235, 235, 235)).resize((500, 700)).filter(ImageFilter.GaussianBlur(3.2))
    src.save(carpeta / "foto_borrosa.jpg", "JPEG", quality=60)
    return carpeta


CATALOGO = {
    **{k: (v["titulo"], v["quien"]) for k, v in muestras().items()},
    "foto_borrosa": ("Foto borrosa y torcida (irá a revisión)", "Diego Castro"),
}


def sembrar(hoy: date | None = None, n: int = 44) -> int:
    """Histórico ficticio para que el tablero no arranque vacío. Idempotente."""
    hoy = hoy or date.today()
    con = servicio.conectar()
    try:
        if con.execute("SELECT COUNT(*) c FROM documentos WHERE semilla=1").fetchone()["c"]:
            return 0
        rnd = random.Random(11)
        nombres = ["Carlos Pérez", "Ana Rojas", "Luis Gómez", "Mario Vega", "Sofía Ríos", "Pedro Mora",
                   "Laura Díaz", "Diego Castro", "Marta Silva", "Jorge León"]
        zonas = ["CPF-1", "CPF-2", "CLUSTER-12", "CLUSTER-30"]
        for i in range(n):
            dias = rnd.randint(1, 28)
            f = hoy - timedelta(days=dias)
            tipo = rnd.choices(["PTW", "VEH", "HER", "SAL"], weights=[5, 3, 2, 1])[0]
            quien, zona = rnd.choice(nombres), rnd.choice(zonas)
            campos, errores, avisos, estado = {}, [], [], "ok"
            if tipo == "PTW":
                campos = {"numero": f"{180 + i:04d}", "fecha": f.isoformat(), "zona": zona, "trabajo": rnd.choice(["Alturas", "Soldadura", "Izaje", "Espacio confinado"]),
                          "ejecutor": quien, "hora_inicio": "07:30", "hora_cierre": "11:40", "firma_ejecutor": "SI",
                          "firma_supervisor": "SI", "cierre": "SI"}
                if rnd.random() < .12:
                    campos["firma_supervisor"] = "NO"; errores = ["Falta la firma del supervisor."]; estado = "observaciones"
            elif tipo == "VEH":
                campos = {"placa": rnd.choice(["ABC123", "DEF456", "GHI789", "JKL012"]), "fecha": f.isoformat(), "zona": zona, "conductor": quien,
                          "frenos": "OK", "luces": "OK", "llantas": "OK", "extintor": "OK", "cinturones": "OK", "firma_conductor": "SI",
                          "soat_vence": (hoy + timedelta(days=rnd.choice([9, 40, 120, 220]))).isoformat(),
                          "tecno_vence": (hoy + timedelta(days=rnd.choice([75, 150, 300]))).isoformat()}
                if rnd.random() < .15:
                    campos["luces"] = "FALLA"; errores = ["Ítems en falla: Luces. El vehículo no debería operar."]; estado = "observaciones"
            elif tipo == "HER":
                campos = {"equipo": rnd.choice(["Taladro", "Esmeril", "Llave de impacto"]), "codigo": f"HT-{rnd.randint(30, 60):03d}", "fecha": f.isoformat(),
                          "zona": zona, "inspector": quien, "estado": "BUENO",
                          "proxima_inspeccion": (hoy + timedelta(days=rnd.choice([14, 45, 90]))).isoformat(), "firma_inspector": "SI"}
            else:
                campos = {"nombre": quien, "concepto": "APTO", "vigente_hasta": (hoy + timedelta(days=rnd.choice([18, 120, 250]))).isoformat()}
                zona = ""
            if i in (7, 21):
                estado, errores, avisos = "revision", [], ["No se pudo leer bien el documento. Pasa a revisión de HSE."]
                campos = {}; tipo = None
            clave = servicio.clave_de(tipo, campos)
            creado = datetime.combine(f, datetime.min.time()).replace(hour=rnd.randint(7, 17), minute=rnd.randint(0, 59))
            con.execute(
                "INSERT INTO documentos (creado, subido_por, tipo, estado, campos, errores, avisos, confianza, zona, fecha_doc, clave, semilla)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,1)",
                (creado.isoformat(timespec="seconds"), quien, tipo, estado, json.dumps(campos, ensure_ascii=False),
                 json.dumps(errores, ensure_ascii=False), json.dumps(avisos, ensure_ascii=False),
                 1.0 if estado != "revision" else 0.3, campos.get("zona") or "", campos.get("fecha") or "", clave))
        con.commit()
        return n
    finally:
        con.close()
