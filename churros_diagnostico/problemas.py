"""Revisiones. Cada una devuelve una lista de Problema; si no pudo revisar, lanza NoSePudo.

Para agregar otra: escribe la función y ponla en REVISIONES.
"""
import json
import os
import shutil
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

from .datos import NoSePudo, cierres, correr, servicios_con_fallo, tamano

Problema = namedtuple('Problema', 'titulo consejo grave', defaults=(False,))


def espacio():
    salida, vistos = [], set()
    for ruta in ('/', '/home', '/boot', '/boot/efi'):
        try:
            d = shutil.disk_usage(ruta)
        except (FileNotFoundError, PermissionError):
            continue        # no hay esa carpeta, o no es para usuarios normales
        if (d.total, d.free) in vistos or not d.total:
            continue        # es el mismo disco que otra ya revisada
        vistos.add((d.total, d.free))
        lleno = d.free / d.total < 0.1
        if ruta.startswith('/boot'):
            if lleno:
                salida.append(Problema(f'Casi no queda espacio en {ruta}',
                                       'Quita núcleos viejos antes de actualizar, o la actualización puede fallar.'))
        elif lleno and d.free < 10e9:
            salida.append(Problema(
                'El disco está casi lleno', f'Quedan {tamano(d.free)} en {ruta}. Vacía la papelera y borra lo que '
                'no uses.', grave=d.free < 1e9))
    return salida


def servicios():
    salida = [Problema(f'Falló el servicio {u["description"] or u["unit"]}',
                       f'{u["unit"]}. En la app Servicios puedes ver por qué.')
              for u in servicios_con_fallo()]
    try:
        # Las apps abiertas desde el menú son «servicios» del usuario: sin repetir la misma app.
        propios = sorted({u['description'] or u['unit'] for u in servicios_con_fallo(usuario=True)})
    except NoSePudo:
        propios = []        # sin sesión de systemd (por ejemplo, como root)
    if propios:
        salida.append(Problema('Algo de tu sesión terminó con error', ', '.join(propios)))
    return salida


def salud_del_disco():
    objetos = json.loads(correr(
        'busctl', '--system', '--json=short', 'call', 'org.freedesktop.UDisks2', '/org/freedesktop/UDisks2',
        'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects'))['data'][0]
    salida, con_datos = [], False
    for interfaces in objetos.values():
        def dato(interfaz, nombre):
            return interfaces.get('org.freedesktop.UDisks2.' + interfaz, {}).get(nombre, {}).get('data')
        # SmartUpdated en 0 quiere decir que nadie ha leído el disco todavía.
        if not (dato('Drive.Ata', 'SmartUpdated') or dato('NVMe.Controller', 'SmartUpdated')):
            continue
        con_datos = True
        if dato('Drive.Ata', 'SmartFailing') or dato('NVMe.Controller', 'SmartCriticalWarning'):
            salida.append(Problema(
                f'El disco {dato("Drive", "Model") or ""} avisa que puede fallar',
                'Copia ya tus archivos importantes a otro lado. Luego revisa o cambia el disco.', grave=True))
    if not con_datos:
        raise NoSePudo('Ningún disco da datos de su salud (es normal en máquinas virtuales y USB).')
    return salida


def reinicio():
    modulos = '/usr/lib/modules'
    otros = os.path.isdir(modulos) and os.listdir(modulos)
    if os.path.exists('/run/reboot-required') or (otros and os.uname().release not in otros):
        return [Problema('Falta reiniciar', 'Una actualización termina de aplicarse cuando reinicies la PC.')]
    return []


def paquetes():
    if not os.path.exists('/var/lib/dpkg/status') or not shutil.which('dpkg'):
        return []           # no es Debian
    if correr('dpkg', '--audit').strip():
        return [Problema('Una instalación se quedó a medias',
                         'Abre una terminal y corre: sudo dpkg --configure -a', grave=True)]
    return []


def cierres_repetidos():
    semana = time.time() - 7 * 86400
    return [Problema(f'{c.programa} se cerró solo {n} veces esta semana',
                     'Actualiza el sistema. Si sigue, crea un informe y repórtalo.')
            for c in cierres(7) if (n := sum(f > semana for f in c.fechas)) >= 3]


REVISIONES = {
    'Espacio en disco': espacio, 'Servicios': servicios, 'Salud del disco': salud_del_disco,
    'Reinicio pendiente': reinicio, 'Paquetes': paquetes, 'Cierres repetidos': cierres_repetidos,
}


def revisar():
    """Devuelve (problemas, no_revisado). `no_revisado` son pares (revisión, motivo)."""
    problemas, no_revisado = [], []
    with ThreadPoolExecutor() as hilos:
        tareas = {nombre: hilos.submit(f) for nombre, f in REVISIONES.items()}
    for nombre, tarea in tareas.items():
        try:
            problemas += tarea.result()
        except NoSePudo as e:
            no_revisado.append((nombre, str(e)))
        except Exception as e:      # una revisión rota no debe esconder a las demás
            no_revisado.append((nombre, f'Error de Diagnóstico: {type(e).__name__}: {e}'))
    return sorted(problemas, key=lambda p: not p.grave), no_revisado
