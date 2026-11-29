# -*- coding: utf-8 -*-
"""Leer y contestar UN chat de WhatsApp Desktop, por número exacto y con el nombre del chat comprobado.

Pensado para que un agente conteste un chat que la persona le pidió atender: nunca escribe a un número que no se
le haya dado.

Uso:  python wa_chat.py leer   <numero con indicativo> "<nombre esperado>"
      python wa_chat.py enviar <numero con indicativo> "<nombre esperado>" <archivo_texto.txt> ["último mensaje suyo ya leído"]

Con el cuarto dato, enviar comprueba que el último mensaje de la otra persona siga siendo ese ("[nota de voz]" si fue
un audio). Si escribió algo después, no manda nada y lo muestra (sale con 11). Pasarlo SIEMPRE que el texto se redactó
después de leer el chat.

Guardas al enviar (si una falla, no manda nada y lo dice):
  1. Espera 3 s sin teclado ni mouse, por si él está en el PC.
  2. Abre el chat por el número exacto (enlace sin texto: con &text= WhatsApp agrega el texto al borrador que haya).
  3. La caja de mensaje tiene que nombrar el número o el nombre esperado. Una cuenta de empresa muestra el nombre del negocio.
  4. Limpia la caja, pega y compara con el texto exacto. WhatsApp al frente y foco en la caja antes del Enter.
  5. Después: caja vacía, texto visible en el chat y estado distinto de Pendiente.
Leer no escribe nada. Si el chat pedido ya está abierto, lo lee sin traer la ventana al frente.
"""
import io
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mis_textos as T  # noqa: E402  (funciones de ventana, accesibilidad y foco ya probadas)

HORA = re.compile(r"^\d{1,2}:\d{2}\s*[ap]\.\s*m\.\s*(.*)$")


def es_el_chat(nombre, num, esperado):
    return re.sub(r"\D", "", nombre).endswith(num[-10:]) or bool(esperado and esperado.lower() in nombre.lower())


def caja_del_chat(hwnd, num, esperado, intentos=1):
    for _ in range(intentos):
        caja, nombre = T.caja_abierta(hwnd)
        if caja and es_el_chat(nombre, num, esperado):
            return caja, nombre
        if intentos > 1:
            time.sleep(2)
    return None, (nombre if "nombre" in dir() else "")


def abrir(num, esperado):
    hwnd = T.ventana_wa()
    if hwnd and caja_del_chat(hwnd, num, esperado)[0]:
        return hwnd, True
    os.startfile("whatsapp://send?phone=" + num)
    hwnd = None
    for _ in range(25):
        time.sleep(2)
        hwnd = T.ventana_wa()
        if hwnd:
            break
    time.sleep(6)
    return hwnd, False


def textos_del_panel(caja):
    """Solo el panel de esa conversación: el ancestro más alto de la caja que sigue dentro de la columna derecha.

    Se decide por posición (el panel empieza a la derecha de la lista de chats) y la subida se detiene en la ventana
    de WhatsApp. Antes se buscaba la caja "Buscar": con texto escrito en el buscador esa caja pierde su nombre, la
    subida llegaba al escritorio entero y traía texto de otras aplicaciones (falsa alarma del 12-nov a las 9:35)."""
    hwnd = T.ventana_wa()
    try:
        tope = caja.BoundingRectangle.left - 200
    except Exception:  # noqa: BLE001
        tope = 0
    panel = actual = caja
    for _ in range(30):
        try:
            padre = actual.GetParentControl()
            izq = padre.BoundingRectangle.left
            nativo = padre.NativeWindowHandle
        except Exception:  # noqa: BLE001
            padre = None
        if padre is None or izq < tope:
            break
        panel = actual = padre
        if nativo == hwnd:
            break
    filas, pila = [], [(panel, 0)]
    while pila and len(filas) < 700:
        c, d = pila.pop()
        try:
            tipo, n = c.ControlTypeName, " ".join((c.Name or "").split())
        except Exception:  # noqa: BLE001
            continue
        if tipo != "EditControl" and len(n) >= 2:
            filas.append((tipo, n))
        try:
            hijos = c.GetChildren()
        except Exception:  # noqa: BLE001
            hijos = []
        for h in reversed(hijos):
            pila.append((h, d + 1))
    return filas


def leer(num, esperado):
    hwnd, ya = abrir(num, esperado)
    if not hwnd:
        print("WhatsApp Desktop no abrió")
        return 3
    caja, nombre = caja_del_chat(hwnd, num, esperado, intentos=1 if ya else 7)
    if not caja:
        print("el chat abierto no es el pedido:", repr(nombre))
        return 6
    filas = textos_del_panel(caja)
    print("chat:", nombre, "| borrador en la caja:", repr(T.limpio(T.valor(caja)))[:120])
    quitar = ("Adjuntar", "Emojis, GIF, Stickers", "Mensaje de voz", "Enviar", "wds-ic-read", "Videollamada", "Llamada",
              "Catálogo", "Buscar", "Menú")
    utiles = [(t, n) for t, n in filas if n not in quitar and not n.startswith(("La IA de Meta", "Actualmente, esta empresa"))]
    for tipo, n in utiles[-44:]:
        print("  ", tipo[:13], "|", n[:2000])
    return 0


SOLO_HORA = re.compile(r"^\d{1,2}:\d{2}\s*[ap]\.\s*m\.$")
RUIDO = re.compile(r"^(\d+ mensajes? no leídos?|hoy|ayer)$", re.I)


def ultimo_de_la_otra_persona(caja):
    """Último mensaje que escribió la otra persona en el chat abierto ("[nota de voz]" si fue un audio)."""
    quien, ultimo = None, ""
    for tipo, n in textos_del_panel(caja):
        if tipo == "GroupControl" and n.endswith(":") and len(n) < 70:
            quien = n[:-1].strip().lower()
        elif quien and quien != "tú":
            if tipo == "TextControl" and not SOLO_HORA.match(n) and not RUIDO.match(n):
                ultimo = n
            elif tipo == "ButtonControl" and n.lower().startswith(("reproducir mensaje de voz", "pausar mensaje de voz")):
                ultimo = "[nota de voz]"
    return ultimo


def enviar(num, esperado, archivo, si_ultimo=None):
    import pyautogui
    import pyperclip
    texto = io.open(archivo, encoding="utf-8").read().strip()
    print(f"para: +{num} ({esperado}) | {len(texto)} caracteres\n{texto}\n---")
    if not T.tomar_candado():
        print("ABORTA: otro programa tiene la ventana de WhatsApp y siguió con ella 2 minutos. Nada se envió.")
        return 10
    fin = time.time() + 120
    while T.inactivo_s() < 3:
        if time.time() > fin:
            print("ABORTA: hay alguien usando el PC. Nada se envió.")
            return 5
        time.sleep(0.5)
    hwnd, _ya = abrir(num, esperado)
    if not hwnd:
        print("ABORTA: WhatsApp Desktop no abrió.")
        return 3
    if not T.al_frente(hwnd):
        print("ABORTA: Windows no dejó poner WhatsApp al frente. Nada se envió.")
        return 4
    caja, nombre = caja_del_chat(hwnd, num, esperado, intentos=7)
    if not caja:
        print(f"ABORTA: el chat abierto no es el pedido (caja: {nombre!r}). Nada se envió.")
        return 6
    print("chat correcto:", nombre)
    if si_ultimo is not None:
        # Pasó una vez: el contacto escribió "Ya te cuento" y un minuto después salió un mensaje redactado antes de
        # verlo. Con esta guarda, si la otra persona escribió algo después de lo leído, no se envía y se muestra.
        ahora = ultimo_de_la_otra_persona(caja)
        if T.comparable(ahora) != T.comparable(si_ultimo):
            print(f"ABORTA: la otra persona escribió después de lo leído. Su último mensaje ahora: {ahora!r}. Nada se envió.")
            return 11
    ok = False
    for _ in range(2):
        caja, nombre = caja_del_chat(hwnd, num, esperado)
        if not caja or not T.con_foco(hwnd, caja):
            break
        pyautogui.hotkey("ctrl", "a")
        time.sleep(0.25)
        pyautogui.press("delete")
        time.sleep(0.25)
        pyperclip.copy(texto)
        time.sleep(0.5)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(1.4)
        caja, nombre = caja_del_chat(hwnd, num, esperado)
        if caja and T.comparable(T.valor(caja)) == T.comparable(texto):
            ok = True
            break
    if not ok or T.u.GetForegroundWindow() != hwnd:
        if caja and T.u.GetForegroundWindow() == hwnd:
            pyautogui.hotkey("ctrl", "a")
            time.sleep(0.2)
            pyautogui.press("delete")
        print("ABORTA: el texto no quedó exacto en la caja o se perdió el foco (la caja quedó vacía). Nada se envió.")
        return 8
    if not T.con_foco(hwnd, caja):
        print("ABORTA: la caja no tiene el foco. El texto quedó escrito sin enviar.")
        return 7
    pyautogui.press("enter")
    time.sleep(5)
    fin, vacia, visto, estado = time.time() + 60, False, False, ""
    while True:
        caja, nombre = caja_del_chat(hwnd, num, esperado)
        vacia = caja is not None and T.limpio(T.valor(caja)) == ""
        filas = textos_del_panel(caja) if caja else []
        pista = T.comparable(texto.split("\n")[0])[:42]
        visto = any(pista in T.limpio(n) for t, n in filas if t != "ButtonControl")
        estado = ""
        for t, n in filas:
            m = HORA.match(n) if t == "ButtonControl" else None
            if m:
                estado = m.group(1).strip()
        if (vacia and visto and estado and "pendiente" not in estado.lower()) or time.time() > fin:
            break
        time.sleep(5)
    print(f"caja vacía: {vacia} | se ve en el chat: {visto} | estado: {estado or 'sin leer'}")
    return 0 if (vacia and visto and estado and "pendiente" not in estado.lower()) else 9


if __name__ == "__main__":
    if sys.stdout is not None and hasattr(sys.stdout, "buffer") and not isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    if len(sys.argv) < 4 or sys.argv[1] not in ("leer", "enviar") or (sys.argv[1] == "enviar" and len(sys.argv) < 5):
        print(__doc__)
        sys.exit(1)
    numero = re.sub(r"\D", "", sys.argv[2])
    # WhatsApp se cierra al terminar (ya lo había pedido
    # el 18-nov). Se cierra siempre al terminar, salga bien o mal; --dejar-abierto solo si él lo pide en el momento.
    dejar = "--dejar-abierto" in sys.argv
    sys.argv = [a for a in sys.argv if a != "--dejar-abierto"]
    try:
        if sys.argv[1] == "leer":
            codigo = leer(numero, sys.argv[3])
        else:
            codigo = enviar(numero, sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else None)
    finally:
        if not dejar:
            T.cerrar_whatsapp()
    sys.exit(codigo)
