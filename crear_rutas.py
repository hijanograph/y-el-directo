"""Copia index.html en las rutas que se pueden compartir."""
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sitio = Path("sitio")
hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
dias = [""] + [(hoy + timedelta(days=n)).isoformat() for n in range(400)]
for origen in ("tdm", "puerto", "estacion"):
    for dia in dias:
        carpeta = sitio / origen / dia
        carpeta.mkdir(parents=True, exist_ok=True)
        shutil.copy(sitio / "index.html", carpeta / "index.html")
shutil.copy(sitio / "index.html", sitio / "404.html")