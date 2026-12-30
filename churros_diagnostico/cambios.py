"""Qué se instaló, actualizó o quitó, y qué empezó a fallar después."""
import re
import shutil
import time
from collections import namedtuple
from datetime import datetime
from pathlib import Path

from . import apagones, datos
from .datos import NoSePudo, correr
from .idioma import _, ngettext

Cambio = namedtuple('Cambio', 'fecha accion paquete version')
Dia = namedtuple('Dia', 'fecha hechos cambios')

NUEVO, ACTUALIZADO, QUITADO = _('instalado'), _('actualizado'), _('quitado')
DPKG = {'install': NUEVO, 'upgrade': ACTUALIZADO, 'remove': QUITADO}
PACMAN = {'installed': NUEVO, 'upgraded': ACTUALIZADO, 'downgraded': ACTUALIZADO, 'removed': QUITADO}
# Lo que, si sale mal, afecta a toda la PC: el núcleo, los controladores, la gráfica y las bases del sistema.
IMPORTANTES = re.compile(r'(linux(-image.*|-lts|-zen|-firmware.*)?|kernel(-core)?|firmware-.*|.*-firmware|.*-microcode|'
                         r'mesa.*|libgl1.*|nvidia.*|xserver-xorg.*|xorg-.*|systemd|libc6|glibc|gtk4|libgtk-4-1|'
                         r'libadwaita.*|pipewire|wireplumber|network-?manager|grub.*|niri|kwin.*|xfwm4)(:\w+)?', re.I)


def _leer_registro(ruta):
    try:
        return Path(ruta).read_text(errors='replace')
    except PermissionError:
        raise NoSePudo(_('No se pudo leer {archivo}.').format(archivo=ruta)) from None
    except OSError:
        return ''


def de_dpkg(texto):
    for x in texto.splitlines():
        c = x.split()
        if len(c) == 6 and c[2] in DPKG:
            fecha = datetime.fromisoformat(f'{c[0]} {c[1]}').timestamp()
            yield Cambio(fecha, DPKG[c[2]], c[3].split(':')[0], c[4] if c[2] == 'remove' else c[5])


def de_pacman(texto):
    for cuando, accion, nombre, version in re.findall(
            r'^\[(\S+)\] \[ALPM\] (installed|upgraded|downgraded|removed) (\S+) \((.+)\)$', texto, re.M):
        yield Cambio(datetime.strptime(cuando, '%Y-%m-%dT%H:%M:%S%z').timestamp(), PACMAN[accion], nombre,
                     version.split(' -> ')[-1])


def paquetes(dias=30):
    """El más reciente primero."""
    if Path('/var/log/dpkg.log').exists():
        todos = de_dpkg(_leer_registro('/var/log/dpkg.log.1') + _leer_registro('/var/log/dpkg.log'))
    elif Path('/var/log/pacman.log').exists():
        todos = de_pacman(_leer_registro('/var/log/pacman.log'))
    elif shutil.which('rpm'):       # solo dice cuándo quedó cada uno, no si es nuevo ni qué se quitó
        todos = (Cambio(int(t), ACTUALIZADO, n, v) for t, n, v in (x.split(' ') for x in correr(
            'rpm', '-qa', '--qf', '%{INSTALLTIME} %{NAME} %{VERSION}-%{RELEASE}\\n').splitlines()))
    else:
        raise NoSePudo(_('No encontré el registro de lo que se instala en esta PC.'))
    limite = time.time() - dias * 86400
    return sorted((c for c in todos if c.fecha > limite), key=lambda c: -c.fecha)


def importantes_primero(cambios, propio=''):
    return sorted(cambios, key=lambda c: (c.paquete != propio, not IMPORTANTES.fullmatch(c.paquete)))


def antes_de(fecha, dias=3, propio=''):
    """Lo que cambió en los días previos a una fecha, con lo más sospechoso primero."""
    hace = (time.time() - fecha) / 86400 + dias
    return importantes_primero([c for c in paquetes(hace) if c.fecha <= fecha], propio)


def cuantos(cambios):
    n = len(cambios)
    return ngettext('{n} paquete cambió', '{n} paquetes cambiaron', n).format(n=n)


def _dia(fecha):
    return time.strftime('%Y-%m-%d', time.localtime(fecha))


def por_dia(dias=30):
    """([Dia], [lo que no se pudo leer]), el más reciente primero."""
    hechos, cambios, faltan = {}, {}, []

    def ver_cierres():
        for c in datos.cierres(dias):
            por = {}
            for f in c.fechas:
                por[_dia(f)] = por.get(_dia(f), 0) + 1
            for d, n in por.items():
                hechos.setdefault(d, []).append(_('{programa} se cerró {veces}').format(
                    programa=c.programa, veces=datos.veces(n)))

    def ver_apagones():
        for _arranque, f in apagones.golpes(dias):
            hechos.setdefault(_dia(f), []).append(_('La PC se apagó de golpe'))

    def ver_paquetes():
        for c in paquetes(dias):
            cambios.setdefault(_dia(c.fecha), []).append(c)
    for f in (ver_cierres, ver_apagones, ver_paquetes):
        try:
            f()
        except NoSePudo as e:
            faltan.append(str(e))
    return [Dia(d, hechos.get(d, []), importantes_primero(cambios.get(d, [])))
            for d in sorted({*hechos, *cambios}, reverse=True)], faltan
