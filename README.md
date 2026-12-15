# 📥 Bandeja HSE (demo)

El trabajador **solo sube una foto** del documento. El sistema lo lee, lo valida, lo archiva con nombre estándar, lo registra en un Excel y le **avisa a HSE al instante** (quién lo subió y qué subió). HSE ya no escanea nada.

> **Todo en esta demo es ficticio**: los documentos, nombres, placas y números están inventados. No contiene datos de ninguna empresa.

## Qué hace

1. **Página del trabajador** (`/subir`, PWA): nombre + foto. Se abre con un QR impreso en el formato; no requiere instalar nada (funciona en iPhone y Android).
2. **Lectura automática** (OCR gratis con Tesseract): reconoce si es *permiso de trabajo*, *chequeo de vehículo*, *inspección de herramienta* o *concepto de aptitud* y extrae los campos.
3. **Validación**: firmas, cierre, horas, duplicados, ítems en falla, vencimientos de SOAT / tecnomecánica / inspecciones / aptitud.
4. **Aviso inmediato al trabajador** si hay algo que corregir ("Falta la firma del supervisor").
5. **Archivo y registro**: `archivo/<TIPO>/<AAAA-MM>/<ZONA>/2026-12-15_PTW_CPF1_Perez_45.jpg` + una fila en el registro (descargable en Excel).
6. **Panel de HSE** (`/panel`): avisos en vivo (con aviso emergente del navegador), registro con filtros y búsqueda, vencimientos próximos, indicadores por tipo y zona.
7. **Cierre mensual**: un botón genera el Excel del mes (resumen, permisos, vehículos, herramientas, aptitud solo con datos y pendientes) listo para entregar o para una auditoría.
8. **Cola de revisión**: si la foto sale borrosa o no se entiende, HSE la corrige o la aprueba; solo esos casos requieren una persona.

### Privacidad
Del **concepto de aptitud** (salud) no se guarda la imagen ni el texto: solo *nombre, apto / no apto y fecha de vigencia*.

## Ejecutar en tu computador

```bash
pip install -r requirements.txt
sudo apt install tesseract-ocr tesseract-ocr-spa     # Windows/Mac: instalar Tesseract con el paquete de español
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- Panel: http://localhost:8000/panel
- Probar subida con documentos de muestra: http://localhost:8000/demo
- Para usarla desde un celular en la misma red Wi-Fi: `http://<IP-del-computador>:8000/subir`
  (la cámara del navegador exige HTTPS en un celular; en una red local usa el botón de cámara/galería, o publícala con HTTPS, ver abajo).

Con Docker: `docker build -t bandeja-hse . && docker run -p 8000:8000 bandeja-hse`

## Publicar (para mostrarla desde el celular)
El `Dockerfile` incluye Tesseract. En Render: *New → Web Service → este repositorio → Docker*. Los datos de la demo se regeneran al arrancar.
En el plan gratuito el servicio se "duerme" tras un rato sin uso (la primera carga tarda ~1 minuto).

## Pruebas
```bash
python -m pytest        # 17 pruebas: reglas, lectura, flujo completo, API y Excel
```

## Límites (honestos)
- La demo lee **formatos impresos**. La **letra a mano** se lee peor con Tesseract: en producción se cambiaría solo la función `ocr()` de `app/lector.py` por un servicio de formularios (p. ej. Azure Document Intelligence) y se mantendría la cola de revisión.
- No hay inicio de sesión ni permisos por usuario: es una demo. Antes de usar documentos reales hace falta autenticación, almacenamiento autorizado por la empresa y revisión de sistemas.
- Solo imágenes (JPG/PNG/HEIC), no PDF.
- La integración con OneDrive / Teams / Power Automate no está construida: el diseño de producción depende de lo que permita sistemas.

## Estructura
```
app/lector.py      OCR, clasificación y extracción de campos
app/reglas.py      reglas de validación (puras, con pruebas)
app/servicio.py    base de datos (SQLite), archivado y flujo completo
app/demo_docs.py   documentos de muestra ficticios e histórico de ejemplo
app/main.py        API y páginas
app/static/        subir.html (trabajador) · panel.html (HSE) · demo.html
```

Autor: Franyer López Díaz.

## Publicar la demo (gratis)
- **Render**: *New → Blueprint* y elegir este repositorio (usa `render.yaml`). El plan gratis se duerme tras 15 min sin uso.
- **Local**: `docker build -t bandeja-hse . && docker run -p 8000:8000 bandeja-hse`, o `pip install -r requirements.txt && uvicorn app.main:app`.
