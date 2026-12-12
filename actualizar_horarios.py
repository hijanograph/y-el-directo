#!/usr/bin/env python3
"""Descarga los horarios del Consorcio y genera horarios.json."""
import json, re, sys, unicodedata, urllib.request
from datetime import date, datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

URL = "https://siu.ctmam.ctan.es/es/movil/horarios_lineas_tabla.php?from=1&linea={}"
# Identificadores a revisar; solo cuentan las tablas que unen Málaga y Torre del Mar
LINEAS = [281, *range(318, 336)]
FESTIVOS = {date.fromisoformat(d) for d in """2026-12-08 2026-12-25 2027-01-01 2027-01-06
2027-03-01 2027-03-25 2027-03-26 2027-05-01 2027-08-16 2027-08-19 2027-09-08 2027-10-12 2027-11-01
2027-12-06 2027-12-08 2027-12-25""".split()}

def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())

class Tablas(HTMLParser):
    def __init__(self):
        super().__init__()
        self.filas, self.fila, self.celda, self.titulo, self.h = [], None, None, "", False
    def handle_starttag(self, t, a):
        if t == "tr": self.fila = []
        elif t in ("td", "th") and self.fila is not None: self.celda = ""
        elif t in ("h2", "h3"): self.h = True
    def handle_endtag(self, t):
        if t in ("td", "th") and self.celda is not None:
            self.fila.append(" ".join(self.celda.split())); self.celda = None
        elif t == "tr" and self.fila:
            self.filas.append(self.fila); self.fila = None
        elif t in ("h2", "h3"): self.h = False
    def handle_data(self, d):
        if self.celda is not None: self.celda += d
        if self.h:
            m = re.search(r"M-\d+", d)
            if m: self.titulo = m.group()

def viajes(pagina):
    p = Tablas(); p.feed(pagina)
    cab, res = None, []
    for f in p.filas:
        n = [norm(c) for c in f]
        if any(c.startswith("frecuencia") for c in n):
            cab = n; continue
        if not cab or len(f) != len(cab): continue
        tdm = next((i for i, c in enumerate(cab) if "torre del mar" in c), None)
        mal = [i for i, c in enumerate(cab) if "bus malaga" in c or "heredia" in c]
        mal.sort(key=lambda i: "heredia" in cab[i])  # primero la estación de autobuses
        hora = lambda i: f[i] if re.fullmatch(r"\d{1,2}:\d{2}", f[i]) else None
        m = next((i for i in mal if hora(i)), None)
        if tdm is None or m is None or not hora(tdm): continue
        frec = n[next(i for i, c in enumerate(cab) if c.startswith("frecuencia"))]
        ida = m < tdm
        sale, llega = (hora(m), hora(tdm)) if ida else (hora(tdm), hora(m))
        res.append(("a_tdm" if ida else "a_malaga", sale.zfill(5), llega.zfill(5), frec, p.titulo))
    return res

def bajar(linea):
    for intento in range(3):
        try:
            req = urllib.request.Request(URL.format(linea), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return viajes(r.read().decode(r.headers.get_content_charset() or "utf-8", "replace"))
        except Exception as e:
            print(f"Línea {linea}, intento {intento + 1}: {e}")
    return None

def main():
    res = [bajar(l) for l in LINEAS]
    todos = sorted({v for r in res if r for v in r})
    fallos = sum(r is None for r in res)
    directos = {v[4] for v in todos}
    print(len(todos), "viajes; líneas:", sorted(directos), "; fallos:", fallos)
    # Si algo va mal, fallar para conservar la web publicada anteriormente
    if fallos or "M-260" not in directos or {v[0] for v in todos} != {"a_malaga", "a_tdm"}:
        sys.exit("Datos incompletos: no se publica.")
    datos = {
        "actualizado": datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="minutes"),
        "festivos": sorted(d.isoformat() for d in FESTIVOS),
        "viajes": [dict(zip(("sentido", "sale", "llega", "frec", "linea"), v)) for v in todos],
    }
    with open("horarios.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)

if __name__ == "__main__":
    main()
