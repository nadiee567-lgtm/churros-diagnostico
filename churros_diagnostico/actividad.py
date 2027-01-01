"""Qué programas usan más memoria y procesador en este momento."""
import os
import re
import time
from collections import Counter

from .datos import INTERPRETES, leer
from .idioma import _

PAGINA = os.sysconf('SC_PAGE_SIZE')
NUCLEO = _('El sistema (núcleo)')


def _nombre(pid, comando):
    try:
        nombre = os.path.basename(os.readlink(f'/proc/{pid}/exe').removesuffix(' (deleted)'))
    except OSError:
        return comando      # es de otro usuario
    if not re.search('[a-zA-Z]', nombre):
        return comando      # el archivo se llama como su versión: «2.1.358»
    if not INTERPRETES.match(nombre):
        return nombre
    # Con «python3 app.py» interesa app.py. Con «-c» lo que sigue es código y puede traer claves: no se usa.
    partes = leer(f'/proc/{pid}/cmdline').split('\0')[1:]
    codigo = re.compile(r'-\w*c$' if nombre.startswith('python') else r'-\w*[ceEp]$|--(eval|print)\b')    # «bash -lc»
    while partes and partes[0].startswith('-') and partes[0] != '-m':
        if codigo.match(partes[0]):
            return nombre
        if partes.pop(0) in ('-W', '-X') and partes:     # estas dos llevan un valor aparte
            partes.pop(0)
    if partes and partes[0] == '-m':
        partes.pop(0)
    guion = os.path.basename(partes[0]) if partes else ''
    return guion if re.fullmatch(r'\w[\w.+-]{0,40}', guion) else nombre


def _procesos():
    """{(pid, inicio): (comando, es del núcleo, tiempo de procesador)}"""
    salida = {}
    for pid in filter(str.isdigit, os.listdir('/proc')):
        antes, _par, resto = leer(f'/proc/{pid}/stat').rpartition(')')     # el nombre puede traer paréntesis
        c = resto.split()
        if len(c) > 19:
            salida[pid, c[19]] = antes.partition('(')[2], '2' in (pid, c[1]), int(c[11]) + int(c[12])
    return salida


def _memoria(pid):
    """La memoria compartida se reparte entre quienes la usan (PSS); de otros usuarios solo se ve la propia."""
    m = re.search(r'^Pss:\s+(\d+)', leer(f'/proc/{pid}/smaps_rollup'), re.M)
    if m:
        return int(m[1]) * 1024
    c = leer(f'/proc/{pid}/statm').split()
    return (int(c[1]) - int(c[2])) * PAGINA if len(c) > 2 else 0


def _total():
    # Los dos últimos campos (guest) ya van dentro de los primeros.
    return sum(map(int, leer('/proc/stat').splitlines()[0].split()[1:9]))


def medir(segundos=1, cuantos=8):
    """(memoria, procesador): listas de (programa, bytes) y (programa, % de todo el procesador)."""
    total, antes = _total(), _procesos()
    time.sleep(segundos)
    ahora, total = _procesos(), max(1, _total() - total)
    memoria, procesador = Counter(), Counter()
    for (pid, inicio), (comando, nucleo, usado) in ahora.items():
        nombre = NUCLEO if nucleo else _nombre(pid, comando)
        if not nucleo:
            memoria[nombre] += _memoria(pid)
        procesador[nombre] += 100 * (usado - antes.get((pid, inicio), (0, 0, 0))[2]) / total
    return memoria.most_common(cuantos), [(k, v) for k, v in procesador.most_common(cuantos) if v >= 0.5]
