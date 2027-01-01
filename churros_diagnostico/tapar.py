"""Tapa lo personal antes de compartir un texto.

Ante la duda tapa de más: un informe con un número tapado sirve, uno con una clave no.
Aun así no lo ve todo; por eso el informe se enseña y se puede editar antes de compartirlo.
"""
import getpass
import ipaddress
import pwd
import re
import socket
from pathlib import Path

from .idioma import _

GENERICOS = {'root', 'user', 'usuario', 'localhost', 'churros', 'debian', 'linux', 'live', 'home', 'system',
             'admin', 'administrator', 'session', 'desktop', 'arch', 'niri', 'xfce'}
UNIDADES = ('service', 'scope', 'slice', 'socket', 'timer', 'mount', 'target', 'device', 'path', 'automount', 'swap')

MARCAS = {'[clave]': _('[clave]'), '[usuario]': _('[usuario]'), '[correo]': _('[correo]'), '[red]': _('[red]')}

CLAVE = r'''(?:pass(?:word|wd|phrase)?|contrase[ñn]a|clave|secret|token|api[_-]?key|access[_-]?key|
            psk|authorization|cookie|session[_-]?id)'''
REGLAS = [(re.compile(p, re.I | re.X | re.S), por) for p, por in [
    (r'-----BEGIN\ [^-]*PRIVATE\ KEY-----.*?(?:-----END\ [^-]*-----|\Z)', '[clave]'),
    (r'(\b[a-z][a-z0-9+.-]{0,20}://)[^\s/@]{1,300}@', r'\1[clave]@'),
    (r'\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}', r'\1 [clave]'),
    # clave=valor, "clave": "valor", --clave valor
    (rf'((?:[\w-]{{0,40}}{CLAVE}[\w-]{{0,40}})["\']?\s*[=:]\s*)(?!\[clave\])(?:"[^"\n]*"|\'[^\'\n]*\'|[^\s,;&]+)', r'\1[clave]'),
    (rf'(--?[\w-]{{0,40}}{CLAVE}[\w-]{{0,40}}\s+)(?!\[clave\])(?:"[^"\n]*"|\'[^\'\n]*\'|[^\s-]\S*)', r'\1[clave]'),
    (r'\b(?:gh[pousr]_|github_pat_|glpat-|sk-|xox[abprs]-|AKIA|AIza)[A-Za-z0-9_-]{10,}', '[clave]'),
    (r'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*', '[clave]'),
    (r'\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b', '[id]'),
    (r'(?<![0-9a-f:])(?:[0-9a-f]{2}[:_-]){5,}[0-9a-f]{2}(?![0-9a-f:])', '[mac]'),
    (r'\b[0-9a-f]{32,}\b', '[id]'),
    (r'\b((?:serial(?:\ ?number)?|n[uú]mero\ de\ serie|s/n)\s*[:=]\s*)\S+', r'\1[id]'),
    # NetworkManager: added 'ssid' value 'MiRed'; starting connection 'MiRed'
    (r'\b(e?ssid(?:["\']\s+value\b|["\'])?\s*[:=]?\s*)(?:"[^"\n]*"|\'[^\'\n]*\'|[^\s,;]+)', r'\1[red]'),
    (r'\b((?:connection|access\ point|wireless\ network)\s+)(?:"[^"\n]*"|\'[^\'\n]*\')', r'\1[red]'),
    (r'(\bop="connection-[\w-]+"[^\n]*?\sname=)"[^"\n]*"', r'\1[red]'),
    (r'(\bpolicy:\s+set\s+)\'[^\'\n]*\'', r'\1[red]'),
    (rf'(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.(?!(?:{"|".join(UNIDADES)})\b)[a-z]{{2,}}\b', '[correo]'),
    # Van al final: se llevan el resto de la línea.
    (r'(\bauthorization["\']?\s*[=:]\s*["\']?)[^\n"\']+', r'\1[clave]'),
    (r'(\bcookie["\']?\s*:\s*)[^\n]+', r'\1[clave]'),
]]
# Primero IPv6: algunas llevan una IPv4 al final.
IPS = [re.compile(r'(?<![\w.:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?:(?:\.\d{1,3}){3})?(?![\w:])'),
       re.compile(r'(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?!\w|\.\d)')]


def _ip(m):
    texto, cola = m[0], ''
    if texto.endswith(':') and not texto.endswith('::'):
        texto, cola = texto[:-1], ':'       # «connect to 2001:db8::1: refused»
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return m[0]         # una hora, una versión…
    return m[0] if ip.is_loopback or ip.is_unspecified else '[ip]' + cola


def nombres_propios():
    """Usuario, nombre real y nombre de la PC: (palabra, con qué se tapa)."""
    pares = [(socket.gethostname(), '[pc]'), (socket.gethostname().split('.')[0], '[pc]')]
    try:
        yo = pwd.getpwnam(getpass.getuser())
        real = yo.pw_gecos.split(',')[0]
        pares += [(yo.pw_name, '[usuario]'), (real, '[usuario]')]
        pares += [(x, '[usuario]') for x in real.split() if len(x) > 3]
    except (KeyError, OSError):
        pass
    pares = {(p, por) for p, por in pares if len(p) > 2 and p.casefold() not in GENERICOS}
    return sorted(pares, key=lambda x: -len(x[0]))


def tapar(texto, propios=None):
    texto = texto.replace(str(Path.home()), '~') if len(str(Path.home())) > 1 else texto
    for patron, por in REGLAS:
        texto = patron.sub(por, texto)
    for patron in IPS:
        texto = patron.sub(_ip, texto)
    for palabra, por in nombres_propios() if propios is None else propios:
        texto = re.sub(rf'(?<![^\W_]){re.escape(palabra)}(?![^\W_])', lambda _m, por=por: por, texto, flags=re.I)
    # Se tapa siempre con las mismas marcas y se traducen al final: así las reglas no cambian con el idioma.
    for marca, traducida in MARCAS.items():
        texto = texto.replace(marca, traducida)
    return texto
