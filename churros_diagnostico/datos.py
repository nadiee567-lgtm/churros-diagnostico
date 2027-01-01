"""Lee el sistema. No cambia nada, no pide contraseña y no usa internet."""
import glob
import json
import os
import platform
import re
import shutil
import subprocess
from collections import namedtuple
from pathlib import Path

from .idioma import _, ngettext

# Identificador que systemd-coredump pone en el diario (SD_MESSAGE_COREDUMP).
ID_CIERRE = 'fc2e22bc6ee647b6b90729ab34a250b1'


class NoSePudo(Exception):
    """No se pudo leer algo. No es lo mismo que «está bien», y se enseña como tal."""


def correr(*orden, espera=10):
    try:
        r = subprocess.run(orden, capture_output=True, text=True, errors='replace', timeout=espera,
                           stdin=subprocess.DEVNULL, env={**os.environ, 'LC_ALL': 'C.UTF-8'})
    except FileNotFoundError:
        raise NoSePudo(_('Falta el programa {programa}.').format(programa=orden[0])) from None
    except subprocess.TimeoutExpired:
        raise NoSePudo(_('{programa} tardó demasiado.').format(programa=orden[0])) from None
    except OSError as e:
        raise NoSePudo(f'{orden[0]}: {e.strerror}') from None
    if r.returncode:
        lineas = r.stderr.strip().splitlines()
        raise NoSePudo(f'{orden[0]}: {lineas[-1] if lineas else _("código {n}").format(n=r.returncode)}')
    return r.stdout


def leer(ruta):
    try:
        return Path(ruta).read_text(errors='replace').strip('\0\n ')
    except OSError:
        return ''


def pedir_diario():
    """Sin permiso, journalctl no da error: enseña un diario vacío, y eso parecería que todo está bien."""
    if not correr('journalctl', '-q', '-n', '1', '--no-pager', '-o', 'cat', '_PID=1').strip():
        raise NoSePudo(_('Tu usuario no puede leer el diario del sistema. Se arregla agregándolo al grupo '
                       'systemd-journal.'))


def tamano(b):
    if b < 1e9:
        return f'{b / 1e6:.0f} MB'
    return f'{b / 1e9:.1f} GB' if b < 1e12 else f'{b / 1e12:.1f} TB'


# ── Programas que se cerraron ────────────────────────────────────────────
SENALES = {
    'SIGSEGV': _('Quiso usar memoria que no era suya. Es un error del programa.'),
    'SIGABRT': _('Notó un error grave y se detuvo él mismo.'),
    'SIGBUS': _('No pudo leer un archivo o la memoria. Puede ser el programa, el disco lleno o la RAM.'),
    'SIGILL': _('Usó una instrucción que tu procesador no conoce. Puede ser una versión para otra PC.'),
    'SIGFPE': _('Hizo una cuenta imposible, como dividir entre cero. Es un error del programa.'),
    'SIGTRAP': _('Notó un error grave y se detuvo él mismo.'),
    'SIGSYS': _('Intentó algo que el sistema le tiene prohibido.'),
    'SIGXFSZ': _('Quiso escribir un archivo más grande de lo permitido.'),
    'SIGQUIT': _('Alguien o algo le pidió cerrarse y guardar un registro.'),
}

# Aquí el archivo no dice qué se cerró: «python3.13» puede ser cualquier app.
INTERPRETES = re.compile(r'(python|perl|ruby|node|gjs|java|bash|dash|sh|busybox|coreutils)-?[\d.]*(-console)?$')

Cierre = namedtuple('Cierre', 'programa ruta senal fechas mensaje')     # fechas: la más reciente primero


def causa(cierre):
    return SENALES.get(cierre.senal, _('No reconozco la causa de este cierre.'))


def veces(n):
    return ngettext('una vez', '{n} veces', n).format(n=n)


def se_registran_cierres():
    """Debian no instala systemd-coredump de fábrica: sin él, la lista vacía no quiere decir nada."""
    patron = leer('/proc/sys/kernel/core_pattern')
    # Un programa (|/usr/lib/systemd/systemd-coredump) o, visto en systemd 262, @@/run/systemd/coredumpd/kernel
    return bool(re.search('systemd[-/]coredump', patron)) and os.path.exists(patron.lstrip('|@').split()[0])


def texto_del_diario(v):
    """El diario da listas de bytes si hay caracteres raros, y listas de textos si el campo se repite."""
    if isinstance(v, list):
        return bytes(v).decode(errors='replace') if v and isinstance(v[0], int) else str(v[0]) if v else ''
    return v or ''


def agrupar(lineas):
    grupos = {}
    for linea in lineas:
        d = json.loads(linea)
        ruta = texto_del_diario(d.get('COREDUMP_EXE'))
        nombre, comando = os.path.basename(ruta), texto_del_diario(d.get('COREDUMP_COMM'))
        if comando and (not nombre or INTERPRETES.match(nombre)):
            nombre = comando
        nombre = nombre or _('desconocido')
        fecha = int(texto_del_diario(d.get('COREDUMP_TIMESTAMP')) or d['__REALTIME_TIMESTAMP']) / 1e6
        grupos.setdefault((ruta, nombre), Cierre(
            nombre, ruta, texto_del_diario(d.get('COREDUMP_SIGNAL_NAME')), [],
            texto_del_diario(d.get('MESSAGE')))).fechas.append(fecha)
    return list(grupos.values())


def cierres(dias=30):
    """Un Cierre por programa. Sin permisos de administrador solo se ven los del propio usuario."""
    campos = 'COREDUMP_EXE,COREDUMP_COMM,COREDUMP_SIGNAL_NAME,COREDUMP_TIMESTAMP,MESSAGE'
    return agrupar(correr(
        'journalctl', '-q', '-r', '-a', '--no-pager', '-o', 'json', '-n', '500', '--since', f'-{dias}d',
        f'--output-fields={campos}', f'MESSAGE_ID={ID_CIERRE}').splitlines())


def paquete(ruta):
    """Paquete que instaló un archivo, o '' si no es de ninguno."""
    for orden in (('dpkg', '-S', ruta), ('pacman', '-Qoq', ruta), ('rpm', '-qf', '--qf', '%{NAME}', ruta)):
        if ruta and shutil.which(orden[0]):
            try:
                salida = correr(*orden).strip().splitlines()[0]
            except (NoSePudo, IndexError):
                continue
            return salida.split(':')[0] if orden[0] == 'dpkg' else salida      # sin «:amd64», como en cambios.py
    return ''


# ── Servicios ────────────────────────────────────────────────────────────
def servicios_con_fallo(usuario=False):
    alcance = ['--user'] if usuario else []
    return json.loads(correr('systemctl', *alcance, 'list-units', '--failed', '--output=json') or '[]')


# ── Tu PC ────────────────────────────────────────────────────────────────
def _os_release():
    try:
        return platform.freedesktop_os_release()
    except OSError:
        return {}


def sistema():
    so = _os_release()
    version = leer('/etc/churros-version') or so.get('VERSION', '') or so.get('BUILD_ID', '')
    edicion = leer('/etc/churros-edition') or so.get('VARIANT_ID', '')
    # ChurrOS 2.0 lleva el os-release de Debian; lo que lo distingue es /etc/churros-version.
    base = so.get('PRETTY_NAME', 'Linux')
    nombre = f'ChurrOS ({base})' if os.path.exists('/etc/churros-version') else base
    escritorio = os.environ.get('XDG_CURRENT_DESKTOP') or _('sin escritorio')
    return [(_('Sistema'), nombre), (_('Versión'), version or _('desconocida')),
            (_('Edición'), edicion or _('desconocida')),
            (_('Arquitectura'), platform.machine()), (_('Núcleo'), platform.release()),
            (_('Escritorio'), f'{escritorio} ({os.environ.get("XDG_SESSION_TYPE") or _("sin sesión gráfica")})')]


def _procesador():
    for linea in leer('/proc/cpuinfo').splitlines():
        if linea.startswith('model name'):
            return linea.split(':', 1)[1].strip()
    return ''


def _graficas():
    try:
        partes = [x.split('"') for x in correr('lspci', '-mm', '-d', '::03xx').splitlines()]
        tarjetas = [f'{p[3]} {p[5]}' for p in partes if len(p) > 5]
    except NoSePudo:
        tarjetas = []
    if not tarjetas:    # ARM no tiene PCI, y puede faltar lspci: al menos se sabe el controlador
        tarjetas = sorted({x[7:] for f in glob.glob('/sys/class/drm/card[0-9]/device/uevent')
                           for x in leer(f).splitlines() if x.startswith('DRIVER=')})
    return ', '.join(tarjetas)


def equipo():
    dmi = '/sys/class/dmi/id/'
    modelo = ' '.join(filter(None, (leer(dmi + x) for x in ('sys_vendor', 'product_name', 'product_version'))))
    ram = next((int(x.split()[1]) * 1024 for x in leer('/proc/meminfo').splitlines()
                if x.startswith('MemTotal')), 0)
    disco = shutil.disk_usage('/')
    filas = [(_('Equipo'), modelo or leer('/proc/device-tree/model')), (_('Procesador'), _procesador()),
             (_('Gráfica'), _graficas()), (_('Memoria'), tamano(ram) if ram else ''),
             (_('Disco del sistema'), _('{libre} libres de {total}').format(
                 libre=tamano(disco.free), total=tamano(disco.total)))]
    return [(k, v or _('No se pudo leer')) for k, v in filas]
