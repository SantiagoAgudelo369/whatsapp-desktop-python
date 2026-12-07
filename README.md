# WhatsApp Desktop desde Python, con guardas

Dos herramientas para que un agente (o un script) use WhatsApp Desktop en Windows sin escribir en el chat
equivocado. Leen la ventana por accesibilidad (UI Automation) y comprueban cada paso antes de tocar Enter.

Lo que las hizo necesarias: buscar un contacto por nombre con Ctrl+F abre a veces otro chat, porque la búsqueda
también encuentra el texto de los mensajes. Por eso todo se abre por número exacto y se verifica el nombre del chat.

*English: Python tools that let a script or an AI agent read and reply to WhatsApp Desktop chats on Windows through UI
Automation, with checks before every Enter so a message never lands in the wrong chat.*

## Instalación

Windows 10 u 11, Python 3.10 o más nuevo y WhatsApp Desktop de la Microsoft Store, con la sesión ya abierta.

```powershell
git clone https://github.com/SantiagoAgudelo369/whatsapp-desktop-python
cd whatsapp-desktop-python
pip install uiautomation pyautogui pygetwindow pyperclip pywin32
pip install pyaudiowpatch faster-whisper   # solo para notas de voz
```

## mis_textos.py: textos para ti mismo

Deja en tu propio chat ("Tú") los textos que vas a mandar desde tu cuenta, uno por mensaje.

```powershell
$env:WA_MI_NUMERO = "57300XXXXXXX"
python mis_textos.py textos.txt            # muestra lo que mandaría
python mis_textos.py textos.txt --enviar
```

`textos.txt` separa los mensajes con una línea que solo tiene `---`. Un bloque que empieza con
`[imagen] C:\ruta\captura.png` manda esa imagen y las líneas siguientes van de pie de foto.

## wa_chat.py: leer y contestar un chat

```powershell
python wa_chat.py leer   57300XXXXXXX "Nombre del contacto"
python wa_chat.py enviar 57300XXXXXXX "Nombre del contacto" respuesta.txt "último mensaje suyo que leíste"
```

Con el último argumento, `enviar` comprueba que la otra persona no haya escrito nada nuevo desde que se leyó el chat.
Si escribió, no manda nada y muestra lo nuevo (sale con código 11).

## Lectores que no estorban

| script | qué hace |
|---|---|
| `wa_leer_sin_molestar.py` | lee un chat aunque la ventana esté minimizada, sin quitarle el foco ni el teclado a quien usa el PC |
| `wa_notificaciones.py` | lee los avisos de WhatsApp que Windows guarda en `wpndatabase.db`, sin abrir WhatsApp; `vigilar` espera a que llegue un mensaje de un chat |
| `wa_nota_de_voz.py` | reproduce la última nota de voz de un chat y graba lo que suena en el PC, para transcribirla después |
| `transcribir_es.py` | transcribe ese audio en español con faster-whisper, solo con los modelos que ya están en disco |

## Guardas

1. Espera 3 segundos sin teclado ni mouse, por si alguien está usando el PC.
2. Un candado de archivo evita que dos programas usen la ventana de WhatsApp a la vez.
3. Abre el chat con el enlace `whatsapp://send?phone=<número>`, sin `&text=`: con texto, WhatsApp lo suma al
   borrador que ya hubiera.
4. La caja de mensaje tiene que nombrar el número o el nombre esperado. Si no, no pega nada.
5. Antes de cada Enter: WhatsApp al frente, el foco en la caja y el texto de la caja igual al mensaje.
6. Después: caja vacía, el mensaje visible en el chat y su estado distinto de "Pendiente".
7. Al terminar cierra WhatsApp, para que otra automatización no escriba en un chat que quedó abierto.

## Licencia

MIT (archivo LICENSE).
