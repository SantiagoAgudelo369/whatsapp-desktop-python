# -*- coding: utf-8 -*-
"""Transcribe un audio en español con faster-whisper usando solo los modelos que ya están en disco.

Uso:  "%LOCALAPPDATA%\\Microsoft\\WindowsApps\\python3.11.exe" transcribir_es.py <audio> [modelo=large-v3]
Prueba en la GPU y, si no arranca, en el procesador con el modelo medium. No descarga nada (local_files_only).
Imprime cada tramo con su segundo de inicio y al final el texto corrido.
"""
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
for base in sys.path:
    nv = os.path.join(base, "nvidia")
    if os.path.isdir(nv):
        for sub in os.listdir(nv):
            binp = os.path.join(nv, sub, "bin")
            if os.path.isdir(binp):
                os.add_dll_directory(binp)
                os.environ["PATH"] = binp + os.pathsep + os.environ["PATH"]

from faster_whisper import WhisperModel  # noqa: E402

audio = sys.argv[1]
pedido = sys.argv[2] if len(sys.argv) > 2 else "large-v3"
intentos = [(pedido, "cuda", "int8_float16"), (pedido, "cuda", "int8"), ("medium", "cpu", "int8"), ("small", "cpu", "int8")]
for nombre, donde, tipo in intentos:
    try:
        modelo = WhisperModel(nombre, device=donde, compute_type=tipo, local_files_only=True)
        # Tercer dato opcional: palabras del tema (nombres propios, marcas) para que no las cambie por otras parecidas.
        pista = sys.argv[3] if len(sys.argv) > 3 else None
        tramos, info = modelo.transcribe(audio, language="es", beam_size=5, vad_filter=pista is None,
                                         condition_on_previous_text=True, initial_prompt=pista)
        tramos = list(tramos)
    except Exception as e:  # noqa: BLE001
        print(f"[{nombre} en {donde} ({tipo}) no arrancó: {str(e)[:120]}]", flush=True)
        continue
    print(f"[modelo {nombre} en {donde}, {tipo}; duración {info.duration:.1f} s]")
    for t in tramos:
        print(f"{t.start:5.1f} s | {t.text.strip()}")
    print("---")
    print(" ".join(t.text.strip() for t in tramos))
    break
else:
    print("ningún modelo arrancó")
    sys.exit(2)
