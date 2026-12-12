"""Descarga los horarios del Consorcio y genera horarios.json."""
import json, re, sys, time, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

URL = "https://siu.ctmam.ctan.es/es/movil/horarios_lineas_tabla.php?from=1&linea={}"
LINEAS = [281, *range(318, 336), 339, 340, 341]
LISTA = "https://siu.ctmam.ctan.es/es/movil/horarios_lineas.php"
FESTIVOS = {date.fromisoformat(d) for d in """2026-12-08 2026-12-25 2027-01-01 2027-01-06
2027-03-01 2027-03-25 2027-03-26 2027-05-01 2027-08-16 2027-08-19 2027-09-08 2027-10-12 2027-11-01
2027-12-06 2027-12-08 2027-12-25""".split()}

REQUERIDAS = {"M-260", "M-380"}

NOMBRES = {
    "M-257": "Antequera-Málaga-Torre del Mar",
    "M-260": "Málaga-Torre Benagalbón-Torre del Mar-Vélez Málaga",
    "M-362": "Málaga-Nerja",
    "M-363": "Málaga-Torre del Mar-Hospital Vélez-Torrox",
    "M-364": "Málaga-Torre del Mar-Vélez Málaga-Periana",
    "M-365": "Málaga-Torre del Mar-Vélez Málaga-Riogordo",
    "M-366": "Málaga-Torre del Mar-Cuevas de Nerja",
    "M-367": "Málaga-Torre del Mar-Maro",
    "M-368": "Málaga-Torre del Mar-Motril",
    "M-369": "Almería-Torre del Mar-Málaga",
    "M-370": "Algarrobo-Torre del Mar-Málaga",
    "M-380": "Málaga-Torre del Mar Directo",
    "M-381": "Málaga-Vélez Málaga Directo",
    "M-382": "Salares-Vélez Málaga-Torre del Mar-Málaga",
    "M-383": "Alcaucín-Vélez Málaga-Torre del Mar-Málaga",
}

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
    if not p.titulo:
        m = re.search(r"\b(M-\d+[A-Z]?)\s+-\s+\D", pagina)
        p.titulo = m[1] if m else ""
    cab, res = None, []
    for f in p.filas:
        n = [norm(c) for c in f]
        if any(c.startswith("frecuencia") for c in n):
            cab = n; continue
        if not cab or len(f) != len(cab): continue
        tdm = next((i for i, c in enumerate(cab) if "torre del mar" in c), None)
        mal = [i for i, c in enumerate(cab) if "bus malaga" in c or "heredia" in c]
        mal.sort(key=lambda i: "heredia" in cab[i])
        hora = lambda i: f[i] if re.fullmatch(r"\d{1,2}:\d{2}", f[i]) else None
        m = next((i for i in mal if hora(i)), None)
        if tdm is None or m is None or not hora(tdm): continue
        frec = n[next(i for i, c in enumerate(cab) if c.startswith("frecuencia"))]
        paradas = {"heredia" if "heredia" in cab[i] else "estacion" for i in mal if hora(i)}
        paradas = "ambas" if len(paradas) == 2 else paradas.pop()
        ida = m < tdm
        puerto = next((hora(i).zfill(5) for i in mal if "heredia" in cab[i] and hora(i)), "")
        sale, llega = (hora(m), hora(tdm)) if ida else (hora(tdm), hora(m))
        res.append(("a_tdm" if ida else "a_malaga", sale.zfill(5), llega.zfill(5), frec, p.titulo, paradas, puerto))
    return res

def bajar(linea):
    for intento in range(3):
        try:
            req = urllib.request.Request(URL.format(linea), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return viajes(r.read().decode(r.headers.get_content_charset() or "utf-8", "replace"))
        except Exception as e:
            print(f"Línea {linea}, intento {intento + 1}: {e}")
            time.sleep(2 ** intento)
    return None

class Lista(HTMLParser):
    """Texto de cada fila o enlace de la lista que contiene un código de línea."""
    def __init__(self):
        super().__init__()
        self.texto, self.nombres = [], {}
    def handle_starttag(self, t, a):
        if t in ("tr", "li"): self.cerrar()
    def handle_endtag(self, t):
        if t in ("tr", "li", "a", "table", "ul"): self.cerrar()
    def handle_data(self, d):
        self.texto.append(d)
    def cerrar(self):
        m = re.fullmatch(r"(M-\d+[A-Z]?)\W+(.{5,90})", " ".join(" ".join(self.texto).split()))
        if m:
            self.nombres.setdefault(m[1], m[2])
            self.texto = []
        elif len(" ".join(self.texto).split()) > 1:
            self.texto = []

def descubrir():
    """Identificadores de todas las líneas publicadas, para incluir las nuevas."""
    req = urllib.request.Request(LISTA, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        pagina = r.read().decode("utf-8", "replace")
    ids = {int(i) for i in re.findall(r"linea=(\d+)", pagina)}
    lista = Lista()
    lista.feed(pagina)
    for codigo, nombre in lista.nombres.items():
        NOMBRES.setdefault(codigo, nombre)
    if not ids:
        sys.exit("No se ha podido leer la lista de líneas: no se publica.")
    return ids

def main():
    lineas = sorted(set(LINEAS) | descubrir())
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(bajar, lineas))
    todos = sorted({v for r in res if r for v in r})
    for l, r in zip(lineas, res):
        if l in LINEAS:
            print(f"Línea {l}: {'error' if r is None else len(r)} viajes, "
                  f"{sum(bool(v[6]) for v in r or [])} con Muelle Heredia")
    fallos = sum(r is None for l, r in zip(lineas, res) if l in LINEAS)
    directos = {v[4] for v in todos}
    print(len(todos), "viajes; líneas:", sorted(directos), "; fallos:", fallos)
    if any(not v[4] for v in todos):
        sys.exit("Hay viajes sin código de línea (¿ha cambiado el HTML del Consorcio?): no se publica.")
    faltan = REQUERIDAS - directos
    if fallos or faltan or {v[0] for v in todos} != {"a_malaga", "a_tdm"}:
        sys.exit(f"Datos incompletos (fallos: {fallos}, faltan: {sorted(faltan)}): no se publica.")
    if max(FESTIVOS) < date.today() + timedelta(days=60):
        print(f"::warning::FESTIVOS caduca pronto (último: {max(FESTIVOS)}). Añade los del año siguiente.")
    datos = {
        "nombres": {v[4]: NOMBRES[v[4]] for v in todos if v[4] in NOMBRES},
        "actualizado": datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="minutes"),
        "festivos": sorted(d.isoformat() for d in FESTIVOS),
        "viajes": [dict(zip(("sentido", "sale", "llega", "frec", "linea", "paradas", "puerto"), v)) for v in todos],
    }
    with open("horarios.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    main()
