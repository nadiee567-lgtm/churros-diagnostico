"""Cómo ha ido la PC con el tiempo. Anota un punto por día, solo cuando se usa la app: no hay nada en segundo plano."""
import json
import shutil
import statistics
import time
from collections import namedtuple

from . import componentes, guardado
from .datos import NoSePudo, correr, pedir_diario, tamano
from .idioma import _

ARCHIVO = 'historial.json'
Serie = namedtuple('Serie', 'titulo resumen valores')


def _dia(t):
    return time.strftime('%Y-%m-%d', time.localtime(t))


def anotar():
    """Guarda el punto de hoy y devuelve todos, del más viejo al más nuevo."""
    puntos = guardado.leer(ARCHIVO) or []
    pila = componentes.bateria()
    hoy = {'fecha': int(time.time()), 'libre': shutil.disk_usage('/').free, 'bateria': pila[0] if pila else None}
    if puntos and _dia(puntos[-1]['fecha']) == _dia(hoy['fecha']):
        puntos.pop()
    puntos = [*puntos, hoy][-730:]
    guardado.escribir(ARCHIVO, puntos)
    return puntos


def arranques(dias=120):
    """[(fecha, segundos)]. systemd lo deja en el diario, así que hay historia desde el primer día."""
    pedir_diario()
    salida = []
    for x in correr('journalctl', '-q', '--since', f'-{dias}d', '--no-pager', '-o', 'json',
                    '--output-fields=KERNEL_USEC,INITRD_USEC,USERSPACE_USEC', '_PID=1',
                    'MESSAGE_ID=b07a249cd024414a82dd00cd181378ff').splitlines():     # SD_MESSAGE_STARTUP_FINISHED
        d = json.loads(x)
        partes = [int(d.get(k, 0)) for k in ('KERNEL_USEC', 'INITRD_USEC', 'USERSPACE_USEC')]
        salida.append((int(d['__REALTIME_TIMESTAMP']) / 1e6, round(sum(partes) / 1e6)))
    return salida


def bateria_baja(puntos):
    """Puntos que perdió la batería en los últimos 90 días, si ya hay dos semanas anotadas."""
    p = [x for x in puntos if x['bateria'] is not None and x['fecha'] > puntos[-1]['fecha'] - 90 * 86400]
    return p[0]['bateria'] - p[-1]['bateria'] if p and p[-1]['fecha'] - p[0]['fecha'] >= 14 * 86400 else 0


def dias_para_llenarse(puntos):
    """A como se ha llenado en el último mes; None si no se está llenando o es pronto para saberlo."""
    p = [x for x in puntos if x['fecha'] > puntos[-1]['fecha'] - 30 * 86400]
    dias = (p[-1]['fecha'] - p[0]['fecha']) / 86400
    gastado = p[0]['libre'] - p[-1]['libre']
    return round(p[-1]['libre'] / (gastado / dias)) if dias >= 5 and gastado > 0 else None


def arranque_lento(segundos):
    """(antes, ahora) si los últimos 3 arranques tardan claramente más que los anteriores."""
    if len(segundos) < 7:
        return None
    ahora, antes = statistics.median(segundos[-3:]), statistics.median(segundos[-13:-3])
    return (round(antes), round(ahora)) if ahora > antes * 1.5 and ahora > antes + 10 else None


def series():
    """[Serie] para enseñar. Lo que no se pudo leer lo dice en su resumen."""
    puntos = anotar()
    salida = []
    pila = [p['bateria'] for p in puntos if p['bateria'] is not None]
    if pila:
        salida.append(Serie(_('Batería'), _('Conserva {n} % de su capacidad de fábrica').format(n=pila[-1]), pila))
    quedan = dias_para_llenarse(puntos)
    salida.append(Serie(_('Espacio libre'), tamano(puntos[-1]['libre']) + (
        '. ' + _('A este paso se llena en {n} días').format(n=quedan) if quedan and quedan < 365 else ''),
        [p['libre'] for p in puntos]))
    try:
        s = [x for _t, x in arranques()]
        resumen = _('{n} s la última vez; lo normal son {normal} s').format(
            n=s[-1], normal=round(statistics.median(s))) if s else _('Todavía no hay datos')
    except NoSePudo as e:
        s, resumen = [], str(e)
    salida.append(Serie(_('Tiempo de arranque'), resumen, s))
    return salida, puntos[0]['fecha']
