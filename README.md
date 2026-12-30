# Diagnóstico (prototipo para ChurrOS)

Dice qué anda mal en tu PC, qué programas se cerraron solos y por qué, y arma un informe para pedir
ayuda. La idea viene de [mintreport](https://github.com/linuxmint/mintreport), escrita desde cero en
Python, GTK 4 y libadwaita. El informe sigue lo que pide el
[issue #337](https://github.com/ChurrOS-GNU-Linux/ChurrOS/issues/337).

## Usarlo

```sh
./churros-diagnostico               # la ventana
./churros-diagnostico problemas     # sin escritorio (edición server)
./churros-diagnostico cierres
./churros-diagnostico informe > informe.md
```

Necesita `python3-gi`, `gir1.2-adw-1` y systemd en Debian 13; `python-gobject` y `libadwaita` en Arch.
Opcionales: `pciutils` (nombre de la gráfica) y `udisks2` (salud del disco).

**Debian no trae `systemd-coredump`.** Sin ese paquete los cierres no se registran, y la app lo dice.

## Qué revisa

Espacio en disco, servicios que fallaron, salud del disco (SMART), reinicio pendiente, instalaciones a
medias y programas que se cierran seguido. Lo que no pudo revisar aparece aparte: nunca lo cuenta como bueno.

## Privacidad

- Solo lee. No cambia nada, no pide contraseña y no usa internet.
- El informe no se manda: tú eliges qué incluir, lo lees, lo editas y lo copias o lo guardas.
- Tapa usuario, nombre de la PC, claves, IP, MAC, correos, redes Wi-Fi e identificadores. No puede
  reconocerlo todo: hay que leerlo antes de compartirlo.

## Cómo está hecho

| Archivo | Qué hace |
|---|---|
| `datos.py` | Lee el sistema. No conoce GTK. |
| `problemas.py` | Las revisiones. Para agregar una: escribe la función y ponla en `REVISIONES`. |
| `tapar.py` | Tapa lo personal. |
| `informe.py` | Arma el informe. |
| `ventana.py` | La ventana. |

## Límites

- Sin permisos de administrador solo se ven los cierres de tu usuario.
- La causa de un cierre sale de la señal: dice qué tipo de fallo fue, no la línea del programa.
- La traza del cierre solo aparece si systemd-coredump guarda volcados. Se probó con un texto de ejemplo, no
  con un cierre real.
- Falta probar en ChurrOS instalado, sesiones completas de Plasma, Xfce y Niri, Arch y ARM.

## Pruebas

```sh
/usr/bin/python3 -m unittest discover -s tests -t .
```
