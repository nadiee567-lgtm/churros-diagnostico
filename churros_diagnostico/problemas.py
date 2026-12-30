"""Revisiones. Cada una devuelve una lista de Problema; si no pudo revisar, lanza NoSePudo.

Para agregar otra: escribe la función y ponla en REVISIONES.
"""
import json
import os
import re
import shutil
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

from . import componentes
from .datos import NoSePudo, cierres, correr, leer, pedir_diario, servicios_con_fallo, tamano, veces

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


def memoria():
    kb = {k: int(v) for k, v in re.findall(r'^(\w+):\s+(\d+)', leer('/proc/meminfo'), re.M)}
    if not kb.get('MemTotal') or 'MemAvailable' not in kb:
        raise NoSePudo('El sistema no dice cuánta memoria queda.')
    if kb['MemAvailable'] / kb['MemTotal'] < 0.08:
        return [Problema('Casi no queda memoria libre', f'Quedan {tamano(kb["MemAvailable"] * 1024)}. Cierra '
                         'programas; en «Qué usa más tu PC» ves cuáles gastan más.')]
    return []


def memoria_agotada():
    pedir_diario()
    texto = correr('journalctl', '-q', '--since', '-7d', '--no-pager', '-o', 'cat', '_TRANSPORT=kernel', 'PRIORITY=3',
                   '+', '_SYSTEMD_UNIT=systemd-oomd.service')
    muertos = re.findall(r'Killed process \d+ \((.+?)\)', texto)
    muertos += [x.split('/')[-1] for x in re.findall(r'^Killed (/\S+) due to', texto, re.M)]
    if not muertos:
        return []
    return [Problema(f'La memoria se acabó {veces(len(muertos))} esta semana',
                     f'El sistema tuvo que cerrar: {", ".join(sorted(set(muertos))[:5])}. Usa menos programas a la vez.')]


def apagones():
    """Un arranque que termina sin llegar a shutdown.target no se apagó: se cortó."""
    pedir_diario()
    limite = time.time() - 30 * 86400
    arranques = json.loads(correr('journalctl', '-q', '--list-boots', '--no-pager', '-o', 'json') or '[]')
    limpios = set(correr('journalctl', '-q', '--since', '-31d', '--no-pager', '-o', 'cat', '--output-fields=_BOOT_ID',
                         'UNIT=shutdown.target').split())
    golpes = [a['last_entry'] / 1e6 for a in arranques
              if a['index'] < 0 and a['last_entry'] / 1e6 > limite and a['boot_id'] not in limpios]
    if not golpes:
        return []
    ultimo = time.strftime('%Y-%m-%d', time.localtime(max(golpes)))
    return [Problema(f'La PC se apagó de golpe {veces(len(golpes))} este mes',
                     f'La última, el {ultimo}. Pasa si se acaba la batería, se va la luz, o se traba y la apagas con '
                     'el botón. Puede dañar archivos.')]


def bateria():
    pila = componentes.bateria()
    if pila and pila[0] < 60:
        return [Problema('La batería ya está gastada',
                         f'Conserva {pila[0]} % de lo que duraba nueva. Es normal con los años; se puede cambiar.')]
    return []


def temperatura():
    return [Problema(f'{t.nombre}: está muy caliente ({t.grados} °C)',
                     'Destapa las rejillas, quita el polvo y no la uses sobre la cama.', grave=True)
            for t in componentes.temperaturas() if t.limite > 60 and t.grados >= t.limite - 3]


def controladores():
    return [Problema(f'{p.tipo}: {p.nombre} no tiene controlador',
                     'Esa pieza no va a funcionar. Actualiza el sistema o pide ayuda con un informe.')
            for p in componentes.pci() if p.importante and not p.controlador]


def hora():
    d = dict(x.split('=', 1) for x in correr('timedatectl', 'show').splitlines() if '=' in x)
    if d.get('NTP') == 'no':
        return [Problema('La hora no se ajusta sola', 'Con la hora mal, muchas páginas no abren. Activa la hora '
                         'automática en Configuración.')]
    return []


def conexion():
    """Se lo pregunta a NetworkManager: esta app no se conecta a nada."""
    estado = correr('nmcli', '-t', '-f', 'CONNECTIVITY', 'general').strip()
    if estado == 'unknown':
        raise NoSePudo('NetworkManager no sabe si hay internet.')
    aviso = {'none': ('No hay red', 'Conéctate al Wi-Fi o revisa el cable.'),
             'limited': ('Hay red, pero no internet', 'Reinicia el módem o prueba con otra red.'),
             'portal': ('La red pide que inicies sesión', 'Abre el navegador y sigue los pasos de esa red.')}
    return [Problema(*aviso[estado])] if estado in aviso else []


REVISIONES = {
    'Espacio en disco': espacio, 'Servicios': servicios, 'Salud del disco': salud_del_disco,
    'Reinicio pendiente': reinicio, 'Paquetes': paquetes, 'Cierres repetidos': cierres_repetidos,
    'Memoria': memoria, 'Memoria agotada': memoria_agotada, 'Apagones': apagones, 'Batería': bateria,
    'Temperatura': temperatura, 'Controladores': controladores, 'Hora': hora, 'Internet': conexion,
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
