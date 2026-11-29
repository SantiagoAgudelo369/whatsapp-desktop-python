# -*- coding: utf-8 -*-
"""Lee las notificaciones de WhatsApp que Windows tiene guardadas, sin abrir WhatsApp ni tocar ventanas.

Windows guarda cada aviso (toast) en %LOCALAPPDATA%\\Microsoft\\Windows\\Notifications\\wpndatabase.db (SQLite).
WhatsApp Desktop sigue corriendo en segundo plano aunque su ventana esté cerrada, y cada mensaje que llega deja ahí
un aviso con el nombre del chat y el comienzo del texto. Este programa copia la base a una carpeta temporal y la lee.

Uso:  python wa_notificaciones.py listar [horas=12] [texto que debe traer el nombre del chat]
      python wa_notificaciones.py vigilar "<nombre del chat>" <minutos> ["AAAA-MM-DD HH:MM:SS" desde cuándo]
vigilar termina con 0 cuando llega un aviso nuevo de ese chat (lo imprime) y con 3 si se acaba el tiempo.

Límites: no hay aviso si ese chat está abierto y la ventana de WhatsApp al frente, si el chat está silenciado o si
las notificaciones de WhatsApp están apagadas en Windows. El aviso trae solo el comienzo del mensaje.
Solo se leen los avisos cuya aplicación es WhatsApp.
"""
import datetime as dt
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time

BASE = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Notifications")
EPOCA = dt.datetime(1601, 1, 1)


def copia():
    destino = os.path.join(tempfile.gettempdir(), "wa_notif_" + str(os.getpid()))
    os.makedirs(destino, exist_ok=True)
    for n in ("wpndatabase.db", "wpndatabase.db-wal", "wpndatabase.db-shm"):
        origen = os.path.join(BASE, n)
        if os.path.exists(origen):
            try:
                shutil.copy2(origen, os.path.join(destino, n))
            except OSError:
                pass
    return os.path.join(destino, "wpndatabase.db")


def avisos(horas=12.0):
    """[(fecha y hora local, aplicación, textos del aviso)] de WhatsApp, del más viejo al más nuevo."""
    ruta = copia()
    out = []
    try:
        con = sqlite3.connect(ruta)
        filas = con.execute(
            "SELECT n.ArrivalTime, h.PrimaryId, n.Payload FROM Notification n "
            "JOIN NotificationHandler h ON h.RecordId = n.HandlerId WHERE h.PrimaryId LIKE '%WhatsApp%' ORDER BY n.ArrivalTime").fetchall()
        con.close()
    except sqlite3.Error as e:
        print("no pude leer la base de notificaciones:", e)
        return out
    finally:
        shutil.rmtree(os.path.dirname(ruta), ignore_errors=True)
    limite = dt.datetime.utcnow() - dt.timedelta(hours=horas)
    desfase = dt.datetime.now() - dt.datetime.utcnow()
    for llegada, app, carga in filas:
        cuando = EPOCA + dt.timedelta(microseconds=(llegada or 0) / 10)
        if cuando < limite:
            continue
        xml = carga.decode("utf-8", "replace") if isinstance(carga, (bytes, bytearray)) else str(carga or "")
        textos = [re.sub(r"\s+", " ", t).strip() for t in re.findall(r"<text[^>]*>(.*?)</text>", xml, flags=re.S)]
        textos = [t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'") for t in textos if t]
        out.append((cuando + desfase, app, textos))
    return out


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("listar", "vigilar"):
        print(__doc__)
        return 1
    if sys.argv[1] == "listar":
        horas = float(sys.argv[2]) if len(sys.argv) > 2 else 12.0
        filtro = sys.argv[3].lower() if len(sys.argv) > 3 else ""
        n = 0
        for cuando, _app, textos in avisos(horas):
            if filtro and not (textos and filtro in textos[0].lower()):
                continue
            n += 1
            print(cuando.strftime("%H:%M:%S"), "|", " | ".join(t[:160] for t in textos))
        print("avisos de WhatsApp en las últimas", horas, "horas:", n)
        return 0
    nombre, minutos = sys.argv[2].lower(), float(sys.argv[3])
    desde = dt.datetime.strptime(sys.argv[4], "%Y-%m-%d %H:%M:%S") if len(sys.argv) > 4 else dt.datetime.now()
    fin = time.time() + minutos * 60
    print(time.strftime("%H:%M:%S"), "vigilando avisos de", repr(sys.argv[2]), "posteriores a", desde.strftime("%H:%M:%S"), flush=True)
    latido = time.time()
    while time.time() < fin:
        nuevos = [(c, t) for c, _a, t in avisos(24) if c > desde and t and nombre in t[0].lower()]
        if nuevos:
            print(time.strftime("%H:%M:%S"), "MENSAJE NUEVO de", sys.argv[2] + ":")
            for c, t in nuevos:
                print("   >", c.strftime("%H:%M:%S"), "|", " | ".join(t[1:])[:300])
            return 0
        if time.time() - latido > 1800:
            print(time.strftime("%H:%M:%S"), "sin novedad", flush=True)
            latido = time.time()
        time.sleep(20)
    print(time.strftime("%H:%M:%S"), "se acabó el tiempo sin avisos nuevos")
    return 3


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:  # noqa: BLE001
        pass
    sys.exit(main())
