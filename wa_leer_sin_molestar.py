# -*- coding: utf-8 -*-
"""Lee un chat de WhatsApp Desktop sin quitarle el foco ni el teclado a la persona, aunque la ventana esté minimizada.

Causa que lo hizo nacer: con la ventana MINIMIZADA, la parte web de WhatsApp queda escondida y
ventana_wa() no la encuentra. El vigilante lo reportaba como "WhatsApp Desktop cerrado" y se quedaba ciego (de 10:27
a 15:15 y otra vez a las 16:58). Para leer hay que dibujarla, pero se puede hacer sin activarla:
  1. Si está minimizada, se restaura SIN activar (SW_SHOWNOACTIVATE) y se manda al fondo, detrás de todo.
  2. Se lee por accesibilidad, que no necesita el foco.
  3. Se vuelve a minimizar sin activar (SW_SHOWMINNOACTIVE), tal como estaba.
Nunca usa el teclado ni el mouse, nunca trae la ventana al frente y no cambia de chat: si el chat abierto es otro,
devuelve solo lo que dice la fila de ese chat en la lista (hora y comienzo del último mensaje).

Uso:  python wa_leer_sin_molestar.py <numero con indicativo> "<nombre esperado>"
"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wa_chat as C  # noqa: E402
import mis_textos as T  # noqa: E402

u = ctypes.windll.user32
SIN_MOVER = 0x0001 | 0x0002 | 0x0010      # sin cambiar tamaño, sin mover, sin activar


def ventana_principal():
    """La ventana de la aplicación (marco WinUI), esté minimizada o no. None si WhatsApp no está corriendo con ventana."""
    hs = []

    def cb(hwnd, _l):
        try:
            t = ctypes.create_unicode_buffer(200)
            u.GetWindowTextW(hwnd, t, 200)
            c = ctypes.create_unicode_buffer(200)
            u.GetClassNameW(hwnd, c, 200)
            if c.value == "WinUIDesktopWin32WindowClass" and re.fullmatch(r"(\(\d+\)\s*)?WhatsApp", t.value.strip()) and u.IsWindowVisible(hwnd):
                hs.append(hwnd)
        except Exception:  # noqa: BLE001
            pass
        return True

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb)
    u.EnumWindows(proc, 0)
    return hs[0] if hs else None


def con_ventana_dibujada(leer, espera=4.0):
    """Ejecuta leer(hwnd_web) con la ventana dibujada y la deja como estaba. Devuelve (resultado, estado de la ventana)."""
    marco = ventana_principal()
    if not marco:
        web = T.ventana_wa()
        return (leer(web), "abierta") if web else (None, "sin ventana")
    minimizada = bool(u.IsIconic(marco))
    if minimizada:
        u.ShowWindow(wt.HWND(marco), 4)                                   # restaurar sin activar
        u.SetWindowPos(wt.HWND(marco), wt.HWND(1), 0, 0, 0, 0, SIN_MOVER)   # al fondo: no tapa nada
        time.sleep(espera)
    try:
        web = None
        for _ in range(8):
            web = T.ventana_wa()
            if web:
                break
            time.sleep(0.7)
        return (leer(web) if web else None), ("minimizada" if minimizada else "abierta")
    finally:
        # Se vuelve a minimizar sin activar, salvo que la persona la haya tomado mientras tanto (quedó al frente).
        if minimizada and u.GetForegroundWindow() not in (marco, T.ventana_wa()):
            u.ShowWindow(wt.HWND(marco), 7)


def leer_chat(num, esperado):
    """{'chat_abierto': bool, 'mensajes': [(quién, texto)], 'fila': str}"""
    import wa_vigilar as V

    def leer(web):
        caja, nombre = C.caja_del_chat(web, num, esperado)
        fila = V.fila_chat(esperado)
        if not caja:
            return {"chat_abierto": False, "abierto": nombre, "mensajes": [], "fila": fila}
        return {"chat_abierto": True, "abierto": nombre, "mensajes": V.mensajes(C.textos_del_panel(caja)), "fila": fila}

    return con_ventana_dibujada(leer)


if __name__ == "__main__":
    numero, esperado = re.sub(r"\D", "", sys.argv[1]), sys.argv[2]
    antes = u.GetForegroundWindow()
    r, estado = leer_chat(numero, esperado)
    print("ventana de WhatsApp:", estado, "| el foco no cambió:", u.GetForegroundWindow() == antes)
    if r is None:
        print("no se pudo leer")
        sys.exit(3)
    print("chat abierto:", r["abierto"], "| fila de", esperado + ":", repr(r["fila"]))
    for q, t in r["mensajes"][-10:]:
        print("  ", q, "|", t[:300])
