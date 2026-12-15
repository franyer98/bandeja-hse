
## Publicar la demo (gratis)
- **Render**: *New → Blueprint* y elegir este repositorio (usa `render.yaml`). El plan gratis se duerme tras 15 min sin uso.
- **Local**: `docker build -t bandeja-hse . && docker run -p 8000:8000 bandeja-hse`, o `pip install -r requirements.txt && uvicorn app.main:app`.
