"""Guarda cómo está la PC cuando va bien, para ver después qué es distinto."""
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

from . import componentes, guardado
from .cambios import IMPORTANTES
from .datos import NoSePudo, correr, servicios_con_fallo, sistema
from .idioma import _

ARCHIVO = 'cuando-iba-bien.json'


def _paquetes():
    for orden in (('dpkg-query', '-W', '-f', '${db:Status-Abbrev} ${Package} ${Version}\\n'), ('pacman', '-Q'),
                  ('rpm', '-qa', '--qf', '%{NAME} %{VERSION}-%{RELEASE}\\n')):
        if shutil.which(orden[0]):
            salida = {}
            for x in correr(*orden, espera=30).splitlines():
                c = x.split()
                if orden[0] == 'dpkg-query':
                    if c[0] != 'ii':
                        continue
                    c = c[1:]
                salida.setdefault(c[0], set()).add(c[1])        # puede haber varios núcleos a la vez
            return {k: ', '.join(sorted(v)) for k, v in salida.items()}
    raise NoSePudo(_('No encontré el registro de lo que se instala en esta PC.'))


def _servicios():
    return {u['unit_file']: _('arranca con la PC') for u in json.loads(correr(
        'systemctl', 'list-unit-files', '--type=service', '--state=enabled', '--output=json') or '[]')}


def _piezas(leer):
    return {p.ids: f'{p.nombre} ({p.controlador})' if p.controlador else p.nombre for p in leer()}


PARTES = {      # clave: (título, cómo se lee). Cada una es un diccionario {cosa: cómo está}
    'sistema': (_('Sistema'), lambda: dict(sistema())),
    'fallos': (_('Servicios que fallan'), lambda: {u['unit']: _('falla') for u in servicios_con_fallo()}),
    'servicios': (_('Servicios que arrancan con la PC'), _servicios),
    'dentro': (_('Piezas'), lambda: _piezas(componentes.pci)),
    'usb': (_('Conectado por USB'), lambda: _piezas(componentes.usb)),
    'paquetes': (_('Programas instalados'), _paquetes),
}


def foto():
    salida = {'fecha': int(time.time())}
    with ThreadPoolExecutor() as hilos:
        tareas = {clave: hilos.submit(leer) for clave, (_titulo, leer) in PARTES.items()}
    for clave, tarea in tareas.items():
        try:
            salida[clave] = tarea.result()
        except NoSePudo:
            salida[clave] = None        # no se compara
    return salida


def guardar():
    guardado.escribir(ARCHIVO, foto())


def diferencias(antes, ahora):
    """[(título, [(cosa, qué cambió)])], solo de lo que se pudo leer las dos veces."""
    salida = []
    for clave, (titulo, _leer) in PARTES.items():
        a, b = antes.get(clave), ahora.get(clave)
        if a is None or b is None or a == b:
            continue
        piezas = clave in ('dentro', 'usb')     # la clave es un número: se enseña el nombre
        filas = []
        for k in sorted({*a, *b}, key=lambda k: (not IMPORTANTES.fullmatch(k), k)):
            if a.get(k) == b.get(k):
                continue
            if k not in a:
                filas.append((b[k], _('Es nuevo')) if piezas else (k, _('Nuevo: {estado}').format(estado=b[k])))
            elif k not in b:
                filas.append((a[k], _('Ya no está')) if piezas else (k, _('Ya no: {estado}').format(estado=a[k])))
            else:
                filas.append((k, _('Antes {antes}, ahora {ahora}').format(antes=a[k], ahora=b[k])))
        salida.append((titulo, filas))
    return salida


def comparar():
    """(fecha de la foto, diferencias), o None si nunca se ha guardado."""
    antes = guardado.leer(ARCHIVO)
    return (antes['fecha'], diferencias(antes, foto())) if antes else None
