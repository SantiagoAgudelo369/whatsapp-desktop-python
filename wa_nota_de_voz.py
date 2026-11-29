# -*- coding: utf-8 -*-
"""Reproduce la ÚLTIMA nota de voz de un chat de WhatsApp Desktop y graba lo que suena en el PC.

WhatsApp Desktop no muestra la transcripción ni deja el archivo a la mano. Aquí se le da reproducir a la nota por
accesibilidad (sin mouse ni teclado) y se graba la salida de audio del PC (WASAPI loopback, con PyAudioWPatch).
El .wav se transcribe después con whisper_gpu.py. Mientras graba, la nota suena por los parlantes, y en WhatsApp
queda marcada como escuchada. Si en el PC suena otra cosa a la vez, queda mezclada en la grabación.

Uso:  python -u wa_nota_de_voz.py <numero con indicativo> "<nombre esperado>" <salida.wav> [segundos máximos=150]
Sale con 0 si grabó algo; 6 si el chat abierto no es el pedido; 7 si no hay nota de voz; 8 si no sonó nada.

ESTADO AL 12-NOV-2026: EN ESTE PC NO GRABA. Abrir la salida de audio para grabarla se queda colgado con PyAudioWPatch
(FxSound y Realtek, dentro y fuera de la app de Claude) y la librería soundcard se cae con violación de acceso
(0xC0000005). Nunca se llegó a pulsar nada en WhatsApp.
CAUSA PROBABLE DEL CUELGUE, SIN CONFIRMAR: Kaspersky Plus trata la grabación del audio del PC como acceso al micrófono
y detiene la llamada hasta que alguien conteste su aviso ("... está intentando obtener acceso al micrófono"). A la persona
le salió ese aviso (PID 36632) hacia las 4:47 p. m.; las pruebas corrieron de 4:26 a 4:38 con él lejos del PC.
ANTES DE VOLVER A CORRER ESTO: avisarle a la persona que va a salir ese aviso y que toque "Permitir ahora" mientras el
programa espera. Los ajustes de Kaspersky no se tocan.
LO QUE SE USA: wa_nota_de_cache.py, que saca la nota ya descifrada de la caché local de WhatsApp sin reproducirla.

Lo que costó la primera versión (12-nov): recorría el panel entero del chat cada medio segundo para mirar el botón
(cada recorrido tarda decenas de segundos) y guardaba el audio solo al final, así que al colgarse no quedó nada.
Ahora busca el botón una sola vez empezando por el final del chat, escribe el .wav a medida que suena y termina
con os._exit para no quedarse esperando el cierre del flujo de audio.
"""
import os
import re
import sys
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wa_chat as C  # noqa: E402
import mis_textos as T  # noqa: E402


def di(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def panel_de(caja):
    """El panel de la conversación: igual que C.textos_del_panel, pero devuelve el control."""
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
    return panel


def ultimo_boton_de_voz(caja, tope_nodos=4000):
    """El botón de reproducir (o pausar) de la nota de voz más reciente: se recorre el chat de abajo hacia arriba."""
    pila, vistos = [panel_de(caja)], 0
    while pila and vistos < tope_nodos:
        c = pila.pop()
        vistos += 1
        try:
            tipo, n = c.ControlTypeName, " ".join((c.Name or "").split())
        except Exception:  # noqa: BLE001
            continue
        # OJO: el botón del micrófono de la caja se llama "Mensaje de voz" a secas y está al final del chat. Pulsarlo
        # empieza a GRABAR una nota propia en ese chat. Solo valen los que empiezan por reproducir o pausar.
        if tipo == "ButtonControl" and n.lower().startswith(("reproducir mensaje de voz", "pausar mensaje de voz")):
            return c, vistos
        try:
            hijos = c.GetChildren()
        except Exception:  # noqa: BLE001
            hijos = []
        pila.extend(hijos)          # el último hijo sale primero: lo más reciente del chat
    return None, vistos


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 1
    num, esperado, salida = re.sub(r"\D", "", sys.argv[1]), sys.argv[2], sys.argv[3]
    maximo = float(sys.argv[4]) if len(sys.argv) > 4 else 150.0
    hwnd, ya = C.abrir(num, esperado)
    caja = C.caja_del_chat(hwnd, num, esperado, intentos=1 if ya else 7)[0] if hwnd else None
    if not caja:
        di("el chat abierto no es el pedido; no se reprodujo nada")
        return 6
    boton, vistos = ultimo_boton_de_voz(caja)
    if boton is None:
        di("no hay notas de voz a la vista en ese chat | nodos mirados:", vistos)
        return 7
    di("nota de voz encontrada:", repr(boton.Name), "| nodos mirados:", vistos)

    import pyaudiowpatch as pa
    p = pa.PyAudio()
    disp = p.get_default_wasapi_loopback()
    canales, tasa = int(disp["maxInputChannels"]), int(disp["defaultSampleRate"])
    di("grabando lo que suena en:", disp["name"], "|", canales, "canales |", tasa, "Hz")
    os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
    w = wave.open(salida, "wb")
    w.setnchannels(canales)
    w.setsampwidth(2)
    w.setframerate(tasa)
    estado = {"bytes": 0, "ultimo": 0.0, "abierto": True}

    def llega(datos, _n, _t, _e):
        if estado["abierto"]:
            w.writeframes(datos)
            estado["bytes"] += len(datos)
            estado["ultimo"] = time.time()
        return (None, pa.paContinue)

    flujo = p.open(format=pa.paInt16, channels=canales, rate=tasa, input=True, input_device_index=disp["index"],
                   frames_per_buffer=2048, stream_callback=llega)
    flujo.start_stream()
    time.sleep(0.6)
    previo = estado["bytes"]        # si ya sonaba algo antes de darle reproducir
    if "pausar" in (boton.Name or "").lower():
        di("la nota ya estaba sonando; se graba lo que falta")
    else:
        boton.GetInvokePattern().Invoke()
        di("reproducir pulsado")
    inicio, vio_pausa, motivo = time.time(), False, "se acabó el tiempo máximo"
    while time.time() - inicio < maximo:
        time.sleep(0.5)
        try:
            nombre = (boton.Name or "").lower()
        except Exception:  # noqa: BLE001
            nombre = ""
        if "pausar" in nombre:
            vio_pausa = True
        elif vio_pausa and "reproducir" in nombre:
            motivo = "el botón volvió a 'reproducir'"
            break
        sono = estado["bytes"] > previo
        if time.time() - inicio > 8 and sono and time.time() - estado["ultimo"] > 4:
            motivo = "sonó y luego hubo 4 s de silencio"
            break
        if time.time() - inicio > 15 and not sono:
            motivo = "no sonó nada en 15 s"
            break
    time.sleep(0.8)
    estado["abierto"] = False
    w.close()
    segundos = estado["bytes"] / (2 * canales * tasa)
    di(f"grabado: {segundos:.1f} s | fin: {motivo} | el botón pasó por 'pausar': {vio_pausa} | sonaba algo antes: {previo > 0}")
    di("archivo:", salida)
    sys.stdout.flush()
    os._exit(0 if segundos > 2 else 8)   # sin esperar el cierre del flujo de audio, que se puede quedar colgado


if __name__ == "__main__":
    sys.exit(main())
