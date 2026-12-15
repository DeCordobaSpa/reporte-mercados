"""Baja los últimos 5 días hábiles de la bolsa de NY para dólar/CLP, cobre, oro y Brent,
junto con las próximas fechas importantes, y escribe data/data.json.

Variables de entorno opcionales:
  TWELVEDATA_API_KEY  -> USD/CLP con apertura/máx/mín/cierre confiables (recomendado)
  FINNHUB_API_KEY     -> calendario de resultados de empresas grandes
"""
from __future__ import annotations

import datetime as dt
import email.utils
import xml.etree.ElementTree as ET
import json
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import holidays
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "data.json"
EVENTS_FILE = ROOT / "data" / "eventos.json"
NY = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (reporte-mercados)"}
DIAS = 5

INSTRUMENTOS = [
    {"id": "usdclp", "nombre": "Dólar", "unidad": "CLP por USD", "yahoo": "CLP=X", "decimales": 2},
    {"id": "cobre", "nombre": "Cobre (COMEX)", "unidad": "USD por libra", "yahoo": "HG=F", "decimales": 4},
    {"id": "oro", "nombre": "Oro (COMEX)", "unidad": "USD por onza", "yahoo": "GC=F", "decimales": 2},
    {"id": "brent", "nombre": "Petróleo Brent", "unidad": "USD por barril", "yahoo": "BZ=F", "decimales": 2},
]

# Empresas cuyos resultados suelen mover el mercado o estas materias primas.
EMPRESAS = {
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon", "GOOGL": "Alphabet",
    "META": "Meta", "TSLA": "Tesla", "JPM": "JPMorgan", "GS": "Goldman Sachs", "BAC": "Bank of America",
    "FCX": "Freeport-McMoRan (cobre)", "SCCO": "Southern Copper", "BHP": "BHP", "RIO": "Rio Tinto",
    "NEM": "Newmont (oro)", "XOM": "ExxonMobil", "CVX": "Chevron", "SQM": "SQM",
}


def dias_habiles_ny(hasta: dt.date, n: int) -> list[dt.date]:
    """Los n últimos días hábiles de la NYSE con cierre ya ocurrido, terminando en `hasta`."""
    feriados = holidays.financial_holidays("NYSE", years=[hasta.year - 1, hasta.year])
    dias, d = [], hasta
    while len(dias) < n:
        if d.weekday() < 5 and d not in feriados:
            dias.append(d)
        d -= dt.timedelta(days=1)
    return sorted(dias)


def ultimo_dia_cerrado(ahora: dt.datetime) -> dt.date:
    hoy = ahora.date()
    # Tras las 17:00 de NY damos por cerrado el día (futuros COMEX/ICE cierran ~17:00).
    return hoy if ahora.hour >= 17 else hoy - dt.timedelta(days=1)


def yahoo_diario(simbolo: str) -> dict[str, dict]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{simbolo}"
    r = requests.get(url, params={"range": "1mo", "interval": "1d"}, headers=UA, timeout=30)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    tz = ZoneInfo(res["meta"].get("exchangeTimezoneName", "America/New_York"))
    q = res["indicators"]["quote"][0]
    filas = {}
    for i, ts in enumerate(res.get("timestamp", [])):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        local = dt.datetime.fromtimestamp(ts, tz)
        fecha = local.date()
        if (local.hour, local.minute) != (0, 0):
            # Barra en curso: lleva la hora de la última transacción. La sesión de
            # futuros que abre a las 18:00 de NY corresponde al día siguiente.
            if local.hour >= 18:
                fecha += dt.timedelta(days=1)
            if fecha.isoformat() in filas:
                continue  # nunca pisar una barra diaria ya cerrada
        filas[fecha.isoformat()] = {"apertura": o, "maximo": h, "minimo": l, "cierre": c}
    return filas


def twelvedata_usdclp(clave: str) -> dict[str, dict]:
    r = requests.get(
        "https://api.twelvedata.com/time_series",
        params={"symbol": "USD/CLP", "interval": "1day", "outputsize": 20, "apikey": clave},
        timeout=30,
    )
    r.raise_for_status()
    js = r.json()
    if js.get("status") != "ok":
        raise RuntimeError(js.get("message", "error Twelve Data"))
    return {
        v["datetime"][:10]: {k2: float(v[k1]) for k1, k2 in
                             (("open", "apertura"), ("high", "maximo"), ("low", "minimo"), ("close", "cierre"))}
        for v in js["values"]
    }


def validar(fila: dict) -> bool:
    """Un día es coherente si apertura y cierre están dentro del rango máx/mín."""
    lo, hi = fila["minimo"], fila["maximo"]
    tol = (hi - lo) * 0.001 + 1e-9
    return lo - tol <= fila["apertura"] <= hi + tol and lo - tol <= fila["cierre"] <= hi + tol


def armar_serie(filas: dict[str, dict], dias: list[dt.date], dec: int) -> list[dict]:
    serie, previo = [], None
    fechas_ordenadas = sorted(filas)
    for d in dias:
        f = d.isoformat()
        fila = filas.get(f)
        if previo is None:  # cierre del día hábil anterior para la variación
            anteriores = [x for x in fechas_ordenadas if x < f]
            previo = filas[anteriores[-1]]["cierre"] if anteriores else None
        if not fila:
            serie.append({"fecha": f, "sin_dato": True})
            continue
        item = {"fecha": f, **{k: round(v, dec) for k, v in fila.items()}}
        if previo:
            item["variacion_pct"] = round((fila["cierre"] / previo - 1) * 100, 2)
        if not validar(fila):
            item["dudoso"] = True
        serie.append(item)
        previo = fila["cierre"]
    return serie


def dolar_observado() -> list[dict]:
    """Dólar observado oficial (Banco Central de Chile) vía mindicador.cl, como referencia."""
    try:
        r = requests.get("https://mindicador.cl/api/dolar", headers=UA, timeout=30)
        r.raise_for_status()
        return [{"fecha": s["fecha"][:10], "valor": s["valor"]} for s in r.json()["serie"][:10]]
    except Exception as e:  # noqa: BLE001
        print(f"Aviso: dólar observado no disponible ({e})", file=sys.stderr)
        return []


def resultados_empresas(clave: str, desde: dt.date, hasta: dt.date) -> list[dict]:
    r = requests.get(
        "https://finnhub.io/api/v1/calendar/earnings",
        params={"from": desde.isoformat(), "to": hasta.isoformat(), "token": clave},
        timeout=30,
    )
    r.raise_for_status()
    eventos = []
    for e in r.json().get("earningsCalendar", []):
        if e.get("symbol") in EMPRESAS:
            momento = {"bmo": "antes de la apertura", "amc": "después del cierre"}.get(e.get("hour"), "")
            eventos.append({
                "fecha": e["date"], "categoria": "Resultados",
                "titulo": f"Resultados {EMPRESAS[e['symbol']]} ({e['symbol']})",
                "detalle": momento, "afecta": afecta_empresa(e["symbol"]), "fuente": "Finnhub",
            })
    return eventos


def afecta_empresa(simbolo: str) -> list[str]:
    if simbolo in ("FCX", "SCCO", "BHP", "RIO"):
        return ["cobre", "usdclp"]
    if simbolo == "NEM":
        return ["oro"]
    if simbolo in ("XOM", "CVX"):
        return ["brent"]
    if simbolo == "SQM":
        return ["usdclp"]
    return ["usdclp", "oro"]


NOTICIAS = [
    ("cobre", "Cobre", "precio del cobre"),
    ("oro", "Oro", "precio del oro"),
    ("brent", "Petróleo", "petróleo Brent OR OPEP"),
    ("usdclp", "Dólar", "dólar peso chileno"),
    ("geo", "Geopolítica", "aranceles OR sanciones OR guerra OR conflicto mercados materias primas"),
]


def noticias(horas: int = 48, por_tema: int = 5) -> list[dict]:
    """Titulares recientes de Google Noticias (Chile, español) por tema."""
    salida, vistos = [], set()
    corte = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=horas)
    for tema, nombre, q in NOTICIAS:
        try:
            r = requests.get(
                "https://news.google.com/rss/search",
                params={"q": f"{q} when:2d", "hl": "es-419", "gl": "CL", "ceid": "CL:es-419"},
                headers=UA, timeout=30,
            )
            r.raise_for_status()
            n = 0
            for it in ET.fromstring(r.content).iter("item"):
                titulo = (it.findtext("title") or "").strip()
                fuente = it.findtext("source") or ""
                if fuente and titulo.endswith(" - " + fuente):
                    titulo = titulo[: -len(fuente) - 3]
                fecha = email.utils.parsedate_to_datetime(it.findtext("pubDate"))
                if fecha < corte or titulo.lower() in vistos:
                    continue
                vistos.add(titulo.lower())
                salida.append({"tema": tema, "nombre": nombre, "titulo": titulo, "fuente": fuente,
                               "link": it.findtext("link"), "fecha": fecha.isoformat()})
                n += 1
                if n >= por_tema:
                    break
        except Exception as e:  # noqa: BLE001
            print(f"Aviso: noticias {nombre}: {e}", file=sys.stderr)
    return salida


def main() -> int:
    ahora = dt.datetime.now(NY)
    dias = dias_habiles_ny(ultimo_dia_cerrado(ahora), DIAS)
    salida = {
        "generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "dias": [d.isoformat() for d in dias],
        "instrumentos": [],
        "errores": [],
    }

    for ins in INSTRUMENTOS:
        fuente = "Yahoo Finance"
        try:
            clave = os.environ.get("TWELVEDATA_API_KEY")
            if ins["id"] == "usdclp" and clave:
                try:
                    filas, fuente = twelvedata_usdclp(clave), "Twelve Data"
                except Exception as e:  # noqa: BLE001
                    salida["errores"].append(f"Twelve Data USD/CLP: {e}; se usa Yahoo")
                    filas = yahoo_diario(ins["yahoo"])
            else:
                filas = yahoo_diario(ins["yahoo"])
            serie = armar_serie(filas, dias, ins["decimales"])
        except Exception as e:  # noqa: BLE001
            salida["errores"].append(f"{ins['nombre']}: {e}")
            serie = []
        salida["instrumentos"].append({
            "id": ins["id"], "nombre": ins["nombre"], "unidad": ins["unidad"],
            "decimales": ins["decimales"], "fuente": fuente, "serie": serie,
        })

    salida["dolar_observado"] = dolar_observado()
    salida["noticias"] = noticias()

    # Fechas importantes: calendario fijo verificado + resultados de empresas.
    hoy = ahora.date()
    limite = hoy + dt.timedelta(days=60)
    eventos = json.loads(EVENTS_FILE.read_text(encoding="utf-8"))["eventos"]
    clave_fh = os.environ.get("FINNHUB_API_KEY")
    if clave_fh:
        try:
            eventos += resultados_empresas(clave_fh, hoy, limite)
        except Exception as e:  # noqa: BLE001
            salida["errores"].append(f"Finnhub: {e}")
    salida["eventos"] = sorted(
        (e for e in eventos if hoy.isoformat() <= e["fecha"] <= limite.isoformat()),
        key=lambda e: e["fecha"],
    )

    OUT.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK {OUT} días={salida['dias']} errores={salida['errores']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
