# -*- coding: utf-8 -*-
"""Deja textos en tu propio chat de WhatsApp Desktop ("Tú"), uno por mensaje, para copiarlos o reenviarlos después.

Sirve cuando un agente prepara textos que la persona va a mandar desde su cuenta: le quedan en el celular, listos.
Requiere WA_MI_NUMERO con tu número (indicativo incluido).

Uso:  python mis_textos.py <archivo.txt>             muestra lo que mandaría
      python mis_textos.py <archivo.txt> --enviar
El archivo es UTF-8 y separa los mensajes con una línea que solo tiene ---
Un bloque que empieza con "[imagen] C:\\ruta\\captura.png" manda esa imagen; las líneas siguientes son el pie de foto.

Guardas (si una falla, se detiene y lo dice):
  1. Espera a que él suelte teclado y mouse 3 segundos.
  2. Abre su chat por el número exacto y comprueba por accesibilidad que la caja de mensaje es la de su chat propio.
     Sin eso no pega nada: el chat abierto puede ser el de un cliente.
  3. Antes de cada Enter: WhatsApp al frente, foco en la caja y el texto de la caja igual al mensaje.
  4. Al final comprueba que cada mensaje se ve en el chat.
"""
import ctypes
import ctypes.wintypes as wt
import io
import os
import re
import sys
import time

if sys.stdout is not None and hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

NUM = re.sub(r"\D", "", os.environ.get("WA_MI_NUMERO", ""))   # tu número, con indicativo
PROPIO = re.compile(r"\(t[uú]\)|\(you\)", re.I)
u = ctypes.windll.user32
k = ctypes.windll.kernel32
CANDADO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wa_en_uso.lock")


def _dueno_candado():
    """pid del programa que tiene la ventana de WhatsApp; None si está libre; -1 si alguien la acaba de tomar."""
    try:
        if time.time() - os.path.getmtime(CANDADO) > 600:
            return None
    except OSError:
        return None
    try:
        pid = int(io.open(CANDADO, encoding="utf-8").read().split()[0])
    except (OSError, ValueError, IndexError):
        return -1
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return None                       # el dueño murió sin soltarla
    codigo = wt.DWORD()
    k.GetExitCodeProcess(h, ctypes.byref(codigo))
    k.CloseHandle(h)
    return pid if codigo.value == 259 else None


def tomar_candado(espera_s=120):
    """Un solo programa a la vez maneja la ventana de WhatsApp (envíos y vigilantes comparten este candado).
    Devuelve False si otro la tiene y sigue con ella pasados espera_s segundos."""
    import atexit
    fin = time.time() + espera_s
    while True:
        try:
            fd = os.open(CANDADO, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            dueno = _dueno_candado()
            if dueno == os.getpid():
                return True
            if dueno is None:
                try:
                    os.remove(CANDADO)
                except OSError:
                    pass
                continue
            if time.time() > fin:
                return False
            time.sleep(2)
            continue
        os.write(fd, f"{os.getpid()} {time.strftime('%H:%M:%S')} {os.path.basename(sys.argv[0])}".encode("utf-8"))
        os.close(fd)
        atexit.register(soltar_candado)
        return True


def soltar_candado():
    if _dueno_candado() == os.getpid():
        try:
            os.remove(CANDADO)
        except OSError:
            pass


def inactivo_s():
    class LII(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]
    dato = LII()
    dato.cbSize = ctypes.sizeof(LII)
    u.GetLastInputInfo(ctypes.byref(dato))
    return ((k.GetTickCount() - dato.dwTime) & 0xFFFFFFFF) / 1000.0


def ventana_wa():
    hs = []

    def cb(hwnd, _):
        t = ctypes.create_unicode_buffer(200)
        u.GetWindowTextW(hwnd, t, 200)
        c = ctypes.create_unicode_buffer(200)
        u.GetClassNameW(hwnd, c, 200)
        # El título tiene que ser exactamente "WhatsApp" (o "(3) WhatsApp" con mensajes sin leer). Con "contiene
        # whatsapp" se coló una pestaña de Brave titulada "Agente de WhatsApp ..." y el envío miró esa ventana (12-nov).
        if re.fullmatch(r"(\(\d+\)\s*)?WhatsApp", t.value.strip()) and c.value == "Chrome_WidgetWin_1" and u.IsWindowVisible(hwnd):
            hs.append(hwnd)
        return True

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb)
    u.EnumWindows(proc, 0)
    return hs[0] if hs else None


def al_frente(hwnd):
    if u.GetForegroundWindow() == hwnd:
        return True
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)
        time.sleep(0.8)
    u.keybd_event(0x12, 0, 0, 0)  # pulsación de Alt: sin ella Windows no cede el foco
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)
    time.sleep(1.2)
    return u.GetForegroundWindow() == hwnd


def subir_sin_foco(hwnd):
    """Deja la ventana encima de las demás sin darle el foco y sin generar teclado ni mouse.

    Para los vigilantes: una ventana tapada del todo por otra deja de dibujarse y lo que se lee de ella por
    accesibilidad puede venir viejo. Usar solo cuando nadie está en el PC."""
    sin_mover = 0x0001 | 0x0002 | 0x0010          # NOSIZE | NOMOVE | NOACTIVATE
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 4)                     # SW_SHOWNOACTIVATE
    u.SetWindowPos(wt.HWND(hwnd), wt.HWND(-1), 0, 0, 0, 0, sin_mover)   # encima de todas
    u.SetWindowPos(wt.HWND(hwnd), wt.HWND(-2), 0, 0, 0, 0, sin_mover)   # y deja de ser "siempre encima"


def recorrer(hwnd, tope=7000):
    import uiautomation as auto
    auto.SetGlobalSearchTimeout(2)
    pila, n = [(auto.ControlFromHandle(hwnd), 0)], 0
    while pila and n < tope:
        c, d = pila.pop()
        n += 1
        try:
            yield c, c.ControlTypeName, (c.Name or "")
        except Exception:  # noqa: BLE001
            continue
        if d < 45:
            try:
                hijos = c.GetChildren()
            except Exception:  # noqa: BLE001
                hijos = []
            for h in reversed(hijos):
                pila.append((h, d + 1))


def caja_abierta(hwnd):
    for c, tipo, nombre in recorrer(hwnd):
        if tipo == "EditControl" and nombre.lower().startswith("escribir un mensaje"):
            return c, nombre
    return None, ""


def es_chat_propio(nombre):
    cola = nombre.lower().replace("escribir un mensaje para", "").strip()
    return bool(PROPIO.search(nombre)) or (len(NUM) >= 10 and re.sub(r"\D", "", nombre).endswith(NUM[-10:]))


def valor(c):
    for patron in ("GetValuePattern", "GetLegacyIAccessiblePattern"):
        try:
            return getattr(c, patron)().Value or ""
        except Exception:  # noqa: BLE001
            continue
    return None


def limpio(t):
    return " ".join((t or "").replace("​", "").replace("﻿", "").split())


def comparable(t):
    """WhatsApp convierte en lista las líneas que empiezan con "- " o "* ": la viñeta no cuenta al comparar."""
    return limpio(re.sub(r"(?m)^\s*[-*•·]\s+", "", (t or "").replace("\r", "")))


def con_foco(hwnd, caja):
    import pyautogui
    try:
        caja.SetFocus()
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.5)
    if u.GetForegroundWindow() != hwnd:
        return False
    if not caja.HasKeyboardFocus:
        r = caja.BoundingRectangle
        pyautogui.click((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        time.sleep(0.5)
    return u.GetForegroundWindow() == hwnd and bool(caja.HasKeyboardFocus)


def archivo_al_portapapeles(ruta):
    """CF_HDROP: DROPFILES (pFiles=20, pt=0,0, fNC=0, fWide=1) + ruta en UTF-16LE + doble nulo."""
    import struct
    from pathlib import Path

    import win32clipboard
    import win32con
    datos = struct.pack("Iiii?xxx", 20, 0, 0, 0, True) + str(Path(ruta).resolve()).encode("utf-16le") + b"\x00\x00\x00\x00"
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_HDROP, datos)
    finally:
        win32clipboard.CloseClipboard()


def mandar_imagen(hwnd, ruta, pie):
    """Devuelve "" si dio Enter con la vista previa abierta; si no, el motivo."""
    import pyautogui
    import pyperclip
    if not os.path.exists(ruta):
        return "no existe el archivo " + ruta
    caja, nombre = caja_abierta(hwnd)
    if not caja or not es_chat_propio(nombre) or not con_foco(hwnd, caja):
        return "perdí el chat o el foco"
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.2)
    pyautogui.press("delete")
    time.sleep(0.2)
    archivo_al_portapapeles(ruta)
    time.sleep(0.6)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(4.5)
    if u.GetForegroundWindow() != hwnd:
        return "WhatsApp dejó de estar al frente tras pegar el archivo"
    cajas = [n for _, t, n in recorrer(hwnd) if t == "EditControl" and not n.lower().startswith("buscar")]
    print("   cajas con el archivo pegado:", cajas)
    if cajas and all(n.lower().startswith("escribir un mensaje") for n in cajas):
        return "no abrió la vista previa del archivo"
    if pie:
        pyperclip.copy(pie)
        time.sleep(0.4)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(1.2)
    if u.GetForegroundWindow() != hwnd:
        return "WhatsApp dejó de estar al frente antes de enviar"
    pyautogui.press("enter")
    time.sleep(5.0)
    return ""


def cerrar_whatsapp():
    """WhatsApp se cierra al terminar: si queda abierto, otra automatización o la persona pueden escribir en el chat equivocado.
    Cierra la ventana y, si el proceso sigue vivo en segundo plano, lo termina."""
    import subprocess
    try:
        import pygetwindow as gw
        for w in gw.getAllWindows():
            if w.title.strip() == "WhatsApp":
                w.close()
        time.sleep(2)
    except Exception:
        pass
    vivo = subprocess.run(["tasklist", "/FI", "IMAGENAME eq WhatsApp.Root.exe"], capture_output=True, text=True,
                          errors="replace").stdout
    if "WhatsApp.Root.exe" in vivo:
        subprocess.run(["taskkill", "/IM", "WhatsApp.Root.exe", "/F"], capture_output=True)
    print("WhatsApp cerrado")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    crudo = io.open(sys.argv[1], encoding="utf-8").read().replace("\r\n", "\n")
    mensajes = [m.strip() for m in re.split(r"(?m)^---\s*$", crudo) if m.strip()]
    print("mensajes:", len(mensajes))
    for i, m in enumerate(mensajes, 1):
        print(f"--- {i} ({len(m)} caracteres)\n{m}")
    if "--enviar" not in sys.argv:
        print("\nMODO SECO. Nada se envió. Agrega --enviar para mandarlo.")
        return 0
    if len(NUM) < 10:
        print("ABORTA: falta WA_MI_NUMERO con tu número (con indicativo, por ejemplo 57300XXXXXXX). Nada se envió.")
        return 9
    import pyautogui
    import pyperclip
    if not tomar_candado():
        print("ABORTA: otro programa tiene la ventana de WhatsApp y siguió con ella 2 minutos. Nada se envió.")
        return 10
    fin = time.time() + 120
    while inactivo_s() < 3:
        if time.time() > fin:
            print("ABORTA: la persona no soltó teclado ni mouse en 2 minutos. Nada se envió.")
            return 5
        time.sleep(0.5)
    os.startfile("whatsapp://send?phone=" + NUM)
    hwnd = None
    for _ in range(20):
        time.sleep(1.5)
        hwnd = ventana_wa()
        if hwnd:
            break
    if not hwnd:
        print("ABORTA: WhatsApp Desktop no abrió.")
        return 3
    time.sleep(4)
    if not al_frente(hwnd):
        print("ABORTA: Windows no dejó poner WhatsApp al frente. Nada se envió.")
        return 4
    caja, nombre = None, ""
    for _ in range(7):
        caja, nombre = caja_abierta(hwnd)
        if caja and es_chat_propio(nombre):
            break
        time.sleep(2)
    if not caja or not es_chat_propio(nombre):
        print(f"ABORTA: el chat abierto no es el chat propio (caja: {nombre!r}). Nada se envió.")
        return 6
    print("chat correcto:", nombre)
    enviados = 0
    for i, m in enumerate(mensajes, 1):
        if m.startswith("[imagen]"):
            primera, _, pie = m.partition("\n")
            motivo = mandar_imagen(hwnd, primera[len("[imagen]"):].strip(), pie.strip())
            if motivo:
                print(f"imagen {i}: NO salió ({motivo})")
            else:
                enviados += 1
                print(f"imagen {i}: Enter dado")
            continue
        caja, nombre = caja_abierta(hwnd)
        if not caja or not es_chat_propio(nombre) or not con_foco(hwnd, caja):
            print(f"ABORTA en el mensaje {i}: perdí el chat o el foco (caja: {nombre!r}). Enviados: {enviados}.")
            return 7
        ok, quedo = False, ""
        for _ in range(2):
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.25)
            pyautogui.press("delete")
            time.sleep(0.25)
            pyperclip.copy(m)
            time.sleep(0.5)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(1.4)
            caja, nombre = caja_abierta(hwnd)
            quedo = comparable(valor(caja)) if caja else "(la caja de mensaje desapareció)"
            if caja and quedo == comparable(m):
                ok = True
                break
            time.sleep(1.5)                     # el árbol de accesibilidad a veces tarda en mostrar lo pegado
            caja, nombre = caja_abierta(hwnd)
            quedo = comparable(valor(caja)) if caja else "(la caja de mensaje desapareció)"
            if caja and quedo == comparable(m):
                ok = True
                break
        if not ok or u.GetForegroundWindow() != hwnd or not es_chat_propio(nombre):
            al_frente_ahora = u.GetForegroundWindow() == hwnd
            if al_frente_ahora and caja and es_chat_propio(nombre):
                pyautogui.hotkey("ctrl", "a")   # que no quede un borrador a medias en su chat
                time.sleep(0.25)
                pyautogui.press("delete")
            print(f"ABORTA en el mensaje {i}: el texto no quedó bien en la caja (se dejó vacía). Enviados: {enviados}.")
            print(f"   chat abierto: {nombre!r} | WhatsApp al frente: {al_frente_ahora}")
            print("   en la caja quedó:", repr(quedo)[:400])
            print("   se esperaba:     ", repr(comparable(m))[:400])
            return 8
        pyautogui.press("enter")
        time.sleep(2.4)
        for _ in range(4):
            caja, nombre = caja_abierta(hwnd)
            if caja and limpio(valor(caja)) == "":
                break
            time.sleep(1.0)
        enviados += 1
        print(f"mensaje {i}: Enter dado")
    time.sleep(2)
    nombres = [limpio(n) for _, tipo, n in recorrer(hwnd) if tipo != "EditControl" and n]
    vistos = []
    for m in mensajes:
        cuerpo = m.partition("\n")[2] if m.startswith("[imagen]") else m
        pista = limpio(cuerpo.split("\n")[0])[:42]
        vistos.append(any(pista in n for n in nombres))
    print(f"enviados: {enviados} de {len(mensajes)} | se ven en el chat: {vistos}")
    return 0 if all(vistos) else 9


if __name__ == "__main__":
    _dejar = "--dejar-abierto" in sys.argv
    sys.argv = [a for a in sys.argv if a != "--dejar-abierto"]
    try:
        _codigo = main()
    finally:
        if not _dejar:
            cerrar_whatsapp()  # 27-nov: WhatsApp se cierra siempre al terminar
    sys.exit(_codigo)
