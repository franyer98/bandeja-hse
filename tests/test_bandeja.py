import io
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import demo_docs, lector, reglas, servicio  # noqa: E402

HOY = date(2026, 12, 15)
HAY_TESSERACT = shutil.which("tesseract") is not None


# ------------------------------------------------------------------ reglas
def ptw(**kw):
    base = dict(numero="0231", fecha="2026-12-15", zona="CPF-1", trabajo="Alturas", ejecutor="Carlos Pérez",
                hora_inicio="07:30", hora_cierre="11:45", firma_ejecutor="SI", firma_supervisor="SI", cierre="SI")
    base.update(kw)
    return base


def test_permiso_completo_es_ok():
    assert reglas.validar("PTW", ptw(), 1.0, HOY)["estado"] == "ok"


@pytest.mark.parametrize("cambio,texto", [
    ({"firma_supervisor": "NO"}, "firma del supervisor"),
    ({"firma_ejecutor": "NO"}, "firma del ejecutor"),
    ({"cierre": "NO"}, "no está cerrado"),
    ({"hora_inicio": "09:00", "hora_cierre": "08:15"}, "no es posterior"),
    ({"fecha": "2026-12-20"}, "futura"),
])
def test_permiso_con_problemas(cambio, texto):
    r = reglas.validar("PTW", ptw(**cambio), 1.0, HOY)
    assert r["estado"] == "observaciones"
    assert any(texto in e for e in r["errores"])


def test_permiso_duplicado():
    r = reglas.validar("PTW", ptw(), 1.0, HOY, duplicado_de=7)
    assert any("ya estaba registrado" in e for e in r["errores"])


def test_baja_confianza_va_a_revision():
    assert reglas.validar("PTW", ptw(), 0.4, HOY)["estado"] == "revision"
    assert reglas.validar(None, {}, 0.0, HOY)["estado"] == "revision"


def test_vehiculo_falla_y_vencimientos():
    campos = dict(placa="XYZ789", fecha="2026-12-15", zona="CPF-2", conductor="Sofía Ríos", frenos="OK", luces="OK",
                  llantas="FALLA", extintor="OK", cinturones="OK", firma_conductor="SI",
                  soat_vence="2026-12-27", tecno_vence="2026-12-01")
    r = reglas.validar("VEH", campos, 1.0, HOY)
    assert any("Llantas" in e for e in r["errores"])
    assert any("vencido" in e for e in r["errores"])      # tecnomecánica ya vencida
    assert any("SOAT vence en 12" in a for a in r["avisos"])


def test_salud_no_apto_avisa():
    r = reglas.validar("SAL", dict(nombre="X", concepto="NO APTO", vigente_hasta="2027-06-01"), 1.0, HOY)
    assert any("NO APTO" in a for a in r["avisos"])


# ------------------------------------------------------------------ lector
def test_extraccion_desde_texto():
    texto = "PERMISO DE TRABAJO\nNo. Permiso: 0231\nFecha: 2026-12-15\nZona: CPF 1\nFirma supervisor: NO\nCierre del permiso: SI"
    assert lector.clasificar(texto + "\nEjecutor: A\nTipo de trabajo: B") == "PTW"
    c = lector.extraer("PTW", texto)
    assert c["numero"] == "0231" and c["zona"] == "CPF-1" and c["firma_supervisor"] == "NO" and c["cierre"] == "SI"


def test_titulo_no_se_confunde_con_campo():
    texto = "CONCEPTO DE APTITUD\nNombre: Laura Díaz\nConcepto: APTO\nVigente hasta: 2027-01-04"
    c = lector.extraer("SAL", texto)
    assert c["concepto"] == "APTO"


# ------------------------------------------------------------------ flujo completo
@pytest.fixture()
def entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(servicio, "RAIZ", tmp_path)
    monkeypatch.setattr(servicio, "DB", tmp_path / "bandeja.db")
    carpeta = demo_docs.generar(HOY)
    return carpeta


pytestmark_ocr = pytest.mark.skipif(not HAY_TESSERACT, reason="Tesseract no instalado")


@pytestmark_ocr
def test_flujo_permiso_ok_y_duplicado(entorno):
    d = servicio.procesar(entorno / "permiso_ok.jpg", "Carlos Pérez", HOY)
    assert d["estado"] == "ok" and d["nombre_archivo"] == "2026-12-15_PTW_CPF1_Perez_1.jpg"
    assert (servicio.RAIZ / "archivo" / "PTW" / "2026-12" / "CPF1" / d["nombre_archivo"]).exists()
    d2 = servicio.procesar(entorno / "permiso_repetido.jpg", "Otro", HOY)
    assert d2["estado"] == "observaciones" and "ya estaba registrado" in d2["errores"][0]


@pytestmark_ocr
def test_foto_borrosa_va_a_revision_y_se_corrige(entorno):
    d = servicio.procesar(entorno / "foto_borrosa.jpg", "Diego", HOY)
    assert d["estado"] == "revision" and d["archivo"].startswith("revision")
    campos = dict(_tipo="PTW", numero="0300", fecha="2026-12-15", zona="CPF-1", trabajo="Alturas",
                  ejecutor="Diego Castro", hora_inicio="07:00", hora_cierre="10:00",
                  firma_ejecutor="SI", firma_supervisor="SI", cierre="SI")
    d2 = servicio.revalidar(d["id"], campos, aprobar=False, hoy=HOY)
    assert d2["estado"] == "ok" and d2["archivo"].startswith("archivo/PTW")
    assert (servicio.RAIZ / d2["archivo"]).exists()
    assert not (servicio.RAIZ / d["archivo"]).exists()


@pytestmark_ocr
def test_salud_no_guarda_imagen_ni_texto(entorno):
    d = servicio.procesar(entorno / "salud_apto.jpg", "Laura Díaz", HOY)
    assert d["tipo"] == "SAL" and d["archivo"] == "" and not d["tiene_imagen"]
    assert servicio.obtener(d["id"])["texto_ocr"] == ""
    assert set(d["campos"]) == {"nombre", "concepto", "vigente_hasta"}


@pytestmark_ocr
def test_api_subida_y_excel(entorno):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        with open(entorno / "permiso_sin_firma.jpg", "rb") as f:
            r = c.post("/api/subir", files={"archivo": ("f.jpg", f, "image/jpeg")}, data={"nombre": "Ana Rojas"})
        j = r.json()
        assert r.status_code == 200 and j["nivel"] == "error" and "supervisor" in j["errores"][0]
        assert c.post("/api/subir", files={"archivo": ("x.jpg", b"no soy imagen", "image/jpeg")}).status_code == 400
        x = c.get("/api/registro.xlsx")
        ws = load_workbook(io.BytesIO(x.content)).active
        assert ws.max_row > 40  # semilla + subida
        assert c.get("/api/resumen").json()["total"] >= 44
        assert c.post("/api/reiniciar").json()["ok"]
        assert c.get("/api/resumen").json()["total"] == 44


@pytestmark_ocr
def test_cierre_mensual(entorno):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        mes = date.today().strftime("%Y-%m")
        for m in ("permiso_ok", "permiso_sin_firma", "vehiculo_falla", "herramienta_mala", "salud_apto"):
            assert c.post(f"/api/muestras/{m}/subir", json={}).status_code == 200
        assert mes in c.get("/api/meses").json()
        r = c.get(f"/api/cierre.xlsx?mes={mes}")
        assert r.status_code == 200
        wb = load_workbook(io.BytesIO(r.content))
        assert wb.sheetnames == ["Resumen", "Permisos", "Vehículos", "Herramientas", "Aptitud (solo datos)", "Pendientes"]
        assert wb["Pendientes"].max_row >= 4          # sin firma, llanta en falla, herramienta mala...
        apt = wb["Aptitud (solo datos)"]
        assert [c.value for c in apt[1]] == ["ID", "Nombre", "Concepto", "Vigente hasta", "Observaciones"]
        assert c.get("/api/cierre.xlsx?mes=2020-01").status_code == 404
        assert c.get("/api/cierre.xlsx?mes=abc").status_code == 400


def test_foto_girada_se_lee(tmp_path):
    from PIL import Image
    from app import demo_docs, lector
    ruta = tmp_path / "p.jpg"
    m = demo_docs.muestras()["permiso_ok"]
    demo_docs.dibujar(m["filas"][0][1], m["filas"][1:], ruta, m["pie"])
    img = Image.open(ruta).rotate(90, expand=True)
    img.save(ruta)
    assert lector.leer(ruta)["tipo"] == "PTW"


def test_planilla_epp(tmp_path):
    from app import demo_docs, lector, reglas
    from datetime import date
    ruta = tmp_path / "e.jpg"
    m = demo_docs.muestras()["epp_ok"]
    demo_docs.dibujar(m["filas"][0][1], m["filas"][1:], ruta, m["pie"])
    r = lector.leer(ruta)
    assert r["tipo"] == "EPP" and r["confianza"] == 1.0
    v = reglas.validar("EPP", r["campos"], r["confianza"], date.today())
    assert v["estado"] == "ok"
