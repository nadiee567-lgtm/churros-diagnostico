# Diagnóstico (prototipo para ChurrOS)

[English](README.en.md)

Dice qué anda mal en tu PC, qué programas se cerraron solos y por qué, y arma un informe para pedir
ayuda. La idea viene de [mintreport](https://github.com/linuxmint/mintreport), escrita desde cero en
Python, GTK 4 y libadwaita. El informe sigue lo que pide el
[issue #337](https://github.com/ChurrOS-GNU-Linux/ChurrOS/issues/337).

![Qué cambió, apagones, historial y código QR](docs/pantallas.png)

Las imágenes tienen datos inventados.

## Usarlo

```sh
./churros-diagnostico               # la ventana
./churros-diagnostico problemas     # sin escritorio (edición server)
./churros-diagnostico cierres
./churros-diagnostico actividad     # qué usa más memoria y procesador
./churros-diagnostico cambios       # qué se instaló y qué empezó a fallar, día por día
./churros-diagnostico apagones      # cuándo se apagó de golpe y qué pasaba
./churros-diagnostico historial     # cómo han ido la batería, el disco y el arranque
./churros-diagnostico comparar --guardar    # cuando la PC va bien
./churros-diagnostico comparar              # cuando falla: qué es distinto
./churros-diagnostico qr            # resumen en código QR, sin internet
./churros-diagnostico componentes   # BIOS, batería, temperaturas, USB y piezas
./churros-diagnostico informe > informe.md
```

Sale en español o en inglés según el idioma de la PC. Para forzarlo: `LANGUAGE=en ./churros-diagnostico`.

Necesita `python3-gi`, `gir1.2-adw-1` y systemd en Debian 13; `python-gobject` y `libadwaita` en Arch.
Opcionales: `pciutils` (piezas y controladores), `usbutils` (nombres de USB), `udisks2` (salud del disco),
NetworkManager (internet) y `libqrencode4` (código QR; en Arch, `qrencode`).

**Debian no trae `systemd-coredump`.** Sin ese paquete los cierres no se registran, y la app lo dice.

Los avisos de memoria agotada, los apagones y el tiempo de arranque necesitan leer el diario del sistema: el
usuario debe estar en el grupo `systemd-journal` (o `adm`). Si no lo está, la app dice que no pudo revisarlo.

## Qué revisa

- **Disco:** espacio y salud (SMART).
- **Sistema:** servicios que fallaron, reinicio pendiente, instalaciones a medias, hora automática, internet.
- **Programas:** los que se cierran seguido y los que el sistema cerró por falta de memoria.
- **PC:** memoria libre, batería gastada, calor, piezas sin controlador y apagones de golpe.
- **Con el tiempo:** si la batería se gasta rápido, el disco se va a llenar o la PC tarda más en arrancar.

Lo que no pudo revisar aparece aparte: nunca lo cuenta como bueno.

## Privacidad

- No cambia nada del sistema, no pide contraseña y no usa internet.
- Lo único que escribe por su cuenta es su historial y lo que guardas para comparar, en
  `~/.local/state/churros-diagnostico/`. Solo lo puede leer tu usuario y no sale de la PC. Puedes borrarlo.
- El código QR se hace en la PC. Quien lo escanee ve el texto que aparece debajo, y lo puedes editar antes.
- El informe no se manda: tú eliges qué incluir, lo lees, lo editas y lo copias o lo guardas.
- Tapa usuario, nombre de la PC, claves, IP, MAC, correos, redes Wi-Fi e identificadores. No puede
  reconocerlo todo: hay que leerlo antes de compartirlo.

## Cómo está hecho

| Archivo | Qué hace |
|---|---|
| `datos.py` | Lee el sistema. No conoce GTK. |
| `problemas.py` | Las revisiones. Para agregar una: escribe la función y ponla en `REVISIONES`. |
| `componentes.py` | Placa, batería, temperaturas, USB y PCI. |
| `actividad.py` | Qué programas usan más memoria y procesador. |
| `cambios.py` | Qué se instaló (dpkg, pacman o rpm) y qué falló cada día. |
| `apagones.py` | Apagones de golpe y qué pasaba antes. Para reconocer otra causa: agrégala a `PISTAS`. |
| `historial.py`, `comparar.py` | Cómo ha ido la PC y qué es distinto de cuando iba bien. |
| `guardado.py` | Lo único que se escribe en el disco. |
| `qr.py` | El código QR, con libqrencode. |
| `idioma.py`, `po/` | Traducciones. Tras cambiar un texto: edita `po/en.po` y corre `./traducir.sh`. |
| `tapar.py` | Tapa lo personal. |
| `informe.py` | Arma el informe. |
| `ventana.py` | La ventana. |

## Límites

- Sin permisos de administrador solo se ven los cierres de tu usuario.
- La causa de un cierre sale de la señal: dice qué tipo de fallo fue, no la línea del programa.
- La traza del cierre solo aparece si systemd-coredump guarda volcados. Se probó con un texto de ejemplo, no
  con un cierre real.
- Falta probar en ChurrOS instalado, sesiones completas de Plasma, Xfce y Niri, Arch y ARM.
- «Qué cambió» junta fechas; no prueba que un paquete sea la causa.
- El historial de batería y disco empieza el día que abres la app: no hay nada en segundo plano.
- En Fedora no se sabe si un paquete es nuevo ni qué se quitó.
- La memoria de programas de otros usuarios es aproximada.
- Calor, batería gastada, memoria agotada, piezas sin controlador, tendencias y apagones que no son por suspensión se
  probaron con datos de ejemplo.

## Pruebas

```sh
/usr/bin/python3 -m unittest discover -s tests -t .
```

## Licencia

[GPL-3.0-only](LICENSE), la misma que ChurrOS. © 2026 nadiee567.

Puedes usarlo, compartirlo y cambiarlo. Si lo distribuyes, conserva los créditos y esta licencia, di qué cambiaste y
entrega el código.
