"""Las veces que la PC se apagó de golpe y qué estaba pasando justo antes."""
import json
import re
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

from .datos import correr, pedir_diario, texto_del_diario
from .idioma import _

Apagon = namedtuple('Apagon', 'fecha motivo consejo lineas')

# De lo que más explica a lo que menos. Solo cuenta lo que dijo el núcleo.
PISTAS = [(re.compile(p, re.I), motivo, consejo) for p, motivo, consejo in [
    (r'Out of memory: Killed', _('Se acabó la memoria.'), _('Usa menos programas a la vez.')),
    (r'critical temperature|temperature.*(critical|shutdown)|thermal.*shutdown', _('Se calentó demasiado.'),
     _('Destapa las rejillas, quita el polvo y no la uses sobre la cama.')),
    (r'GPU HANG|amdgpu.*timeout|NVRM: Xid', _('Se trabó la gráfica.'),
     _('Actualiza el sistema. Si sigue, crea un informe y repórtalo.')),
    (r'I/O error|EXT4-fs error|BTRFS.*(error|corrupt)|nvme.*(timeout(?! set to)|controller is down)', _('Falló el disco.'),
     _('Copia ya tus archivos importantes a otro lado. Luego revisa o cambia el disco.')),
    (r'Kernel panic|\bOops\b|(?-i:\bBUG:)|soft lockup|hard lockup', _('Se trabó el sistema.'),
     _('Actualiza el sistema. Si sigue, crea un informe y repórtalo.')),
]]
DORMIR = re.compile(r'PM: (?:suspend|hibernation:? .*) (entry|exit)')


def explicar(lineas):
    """(motivo, consejo) a partir de [(segundos, quién, mensaje)], de la más vieja a la más nueva."""
    nucleo = [(t, m) for t, quien, m in lineas if quien == 'kernel']
    dormida = [x[1] for _t, m in nucleo if (x := DORMIR.search(m))]
    if dormida and dormida[-1] == 'entry':
        return (_('Estaba suspendida y no volvió a despertar.'),
                _('Se le acabó la batería dormida, o no pudo despertar y la apagaste con el botón. Si pasa seguido, '
                  'apágala en vez de suspenderla.'))
    final = lineas[-1][0] - 300 if lineas else 0
    for patron, motivo, consejo in PISTAS:
        if any(t >= final and patron.search(m) for t, m in nucleo):
            return motivo, consejo
    return (_('No quedó ninguna pista.'),
            _('Es lo normal si se va la luz, se acaba la batería o dejas presionado el botón.'))


def golpes(dias=30):
    """[(arranque, fecha)]. Un arranque que termina sin llegar a shutdown.target no se apagó: se cortó."""
    pedir_diario()
    limite = time.time() - dias * 86400
    arranques = json.loads(correr('journalctl', '-q', '--list-boots', '--no-pager', '-o', 'json') or '[]')
    limpios = set(correr('journalctl', '-q', '--since', f'-{dias + 1}d', '--no-pager', '-o', 'cat',
                         '--output-fields=_BOOT_ID', 'UNIT=shutdown.target').split())
    return [(a['boot_id'], a['last_entry'] / 1e6) for a in arranques
            if a['index'] < 0 and a['last_entry'] / 1e6 > limite and a['boot_id'] not in limpios]


def _leer(golpe):
    arranque, fecha = golpe
    lineas = []
    for x in correr('journalctl', '-q', '-a', '-b', arranque, '-n', '300', '--no-pager', '-o', 'json',
                    '--output-fields=MESSAGE,SYSLOG_IDENTIFIER').splitlines():
        d = json.loads(x)
        lineas.append((int(d['__REALTIME_TIMESTAMP']) / 1e6, texto_del_diario(d.get('SYSLOG_IDENTIFIER')),
                       texto_del_diario(d.get('MESSAGE'))))
    return Apagon(fecha, *explicar(lineas), [f'{time.strftime("%H:%M:%S", time.localtime(t))} {quien}: {m}'
                                             for t, quien, m in lineas[-15:]])


def todos(dias=30):
    """El más reciente primero."""
    with ThreadPoolExecutor(4) as hilos:
        return sorted(hilos.map(_leer, golpes(dias)), key=lambda a: -a.fecha)
