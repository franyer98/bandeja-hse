"""Reglas de validación de HSE. Puras (sin base de datos) para poder probarlas."""
from __future__ import annotations

from datetime import date, datetime

UMBRAL_REVISION = 0.6   # por debajo de esta confianza el documento va a la cola de revisión
DIAS_AVISO = 30         # aviso previo de vencimientos

ETIQUETA_ITEM = {"frenos": "Frenos", "luces": "Luces", "llantas": "Llantas",
                 "extintor": "Extintor", "cinturones": "Cinturones"}


def _d(v: str | None) -> date | None:
    try:
        return datetime.strptime(v, "%Y-%m-%d").date() if v else None
    except ValueError:
        return None


def _venc(nombre: str, v: str | None, hoy: date, errores: list, avisos: list) -> None:
    f = _d(v)
    if not f:
        return
    dias = (f - hoy).days
    if dias < 0:
        errores.append(f"{nombre} vencido el {f:%d/%m/%Y}.")
    elif dias <= DIAS_AVISO:
        avisos.append(f"{nombre} vence en {dias} días ({f:%d/%m/%Y}).")


def validar(tipo: str | None, campos: dict, confianza: float, hoy: date,
            duplicado_de: int | None = None) -> dict:
    """Devuelve {estado, errores, avisos}.

    estado: 'revision' (no se pudo leer bien), 'observaciones' (hay algo que corregir o vigilar) u 'ok'.
    errores = lo que el trabajador debe corregir; avisos = información para HSE.
    """
    if tipo is None or confianza < UMBRAL_REVISION:
        return {"estado": "revision", "errores": [], "avisos": [
            "No se pudo leer bien el documento. Pasa a revisión de HSE."]}

    errores: list[str] = []
    avisos: list[str] = []
    f = campos.get

    # --- campos vacíos (en general)
    faltan = [k for k, v in campos.items() if v in (None, "") and k not in
              ("soat_vence", "tecno_vence", "proxima_inspeccion") and tipo != "EPP"]
    if faltan:
        errores.append("No se lee: " + ", ".join(x.replace("_", " ") for x in faltan) + ".")

    if tipo == "PTW":
        if f("firma_ejecutor") == "NO":
            errores.append("Falta la firma del ejecutor.")
        if f("firma_supervisor") == "NO":
            errores.append("Falta la firma del supervisor.")
        if f("cierre") == "NO":
            errores.append("El permiso no está cerrado.")
        hi, hc = f("hora_inicio"), f("hora_cierre")
        if hi and hc and hc <= hi:
            errores.append(f"La hora de cierre ({hc}) no es posterior a la de inicio ({hi}).")
        fd = _d(f("fecha"))
        if fd and fd > hoy:
            errores.append("La fecha del permiso es futura.")
        if duplicado_de:
            errores.append(f"El permiso No. {f('numero')} ya estaba registrado (documento #{duplicado_de}).")

    elif tipo == "VEH":
        fallas = [ETIQUETA_ITEM[k] for k in ETIQUETA_ITEM if f(k) == "FALLA"]
        if fallas:
            errores.append("Ítems en falla: " + ", ".join(fallas) + ". El vehículo no debería operar.")
        if f("firma_conductor") == "NO":
            errores.append("Falta la firma del conductor.")
        _venc("SOAT", f("soat_vence"), hoy, errores, avisos)
        _venc("Revisión tecnomecánica", f("tecno_vence"), hoy, errores, avisos)

    elif tipo == "HER":
        if f("estado") == "MALO":
            errores.append(f"Herramienta en mal estado: {f('equipo')} ({f('codigo')}). Sacar de servicio.")
        if f("firma_inspector") == "NO":
            errores.append("Falta la firma del inspector.")
        _venc("Próxima inspección", f("proxima_inspeccion"), hoy, errores, avisos)

    elif tipo == "SAL":
        if f("concepto") == "NO APTO":
            avisos.append("Concepto NO APTO. Informar a HSE y al supervisor.")
        _venc("Concepto de aptitud", f("vigente_hasta"), hoy, errores, avisos)

    estado = "observaciones" if (errores or avisos) else "ok"
    return {"estado": estado, "errores": errores, "avisos": avisos}
