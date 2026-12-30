"""Un código QR hecho en la propia PC con libqrencode. El texto no pasa por internet."""
import ctypes

from .datos import NoSePudo
from .idioma import _

LIMITE = 700        # bytes: con más, los cuadritos salen tan chicos que un celular ya no los lee bien
MARGEN = 4          # cuadros blancos alrededor; los pide la norma


class _QRcode(ctypes.Structure):
    _fields_ = [('version', ctypes.c_int), ('width', ctypes.c_int), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def _biblioteca():
    try:
        b = ctypes.CDLL('libqrencode.so.4', use_errno=True)
    except OSError:
        raise NoSePudo(_('Falta libqrencode. En Debian se instala con el paquete libqrencode4, y en Arch con '
                         'qrencode.')) from None
    b.QRcode_encodeData.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    b.QRcode_encodeData.restype = ctypes.POINTER(_QRcode)
    b.QRcode_free.argtypes = [ctypes.POINTER(_QRcode)]
    b.QRcode_free.restype = None
    return b


def matriz(texto):
    """Filas de True (negro) y False (blanco), con su margen."""
    b, datos = _biblioteca(), texto.encode()
    if not datos:
        raise NoSePudo(_('No hay texto que poner en el código.'))
    if len(datos) > LIMITE:
        raise NoSePudo(_('El texto es muy largo para un código QR. Quítale {n} letras.').format(
            n=len(datos) - LIMITE))
    codigo = b.QRcode_encodeData(len(datos), datos, 0, 0)       # versión: la que haga falta; corrección: la más baja
    if not codigo:
        raise NoSePudo(_('No se pudo hacer el código QR.'))
    try:
        n = codigo.contents.width
        filas = [[bool(codigo.contents.data[y * n + x] & 1) for x in range(n)] for y in range(n)]
    finally:
        b.QRcode_free(codigo)
    lado, blanco = [False] * MARGEN, [[False] * (n + 2 * MARGEN)] * MARGEN
    return [*blanco, *(lado + f + lado for f in filas), *blanco]


def para_terminal(texto):
    """Dos filas por renglón, siempre negro sobre blanco aunque la terminal sea oscura."""
    m = matriz(texto)
    m += [[False] * len(m)] * (len(m) % 2)
    signos = {(False, False): ' ', (True, True): '█', (True, False): '▀', (False, True): '▄'}
    return '\n'.join('\033[30;107m' + ''.join(signos[x] for x in zip(m[y], m[y + 1], strict=True)) + '\033[0m'
                     for y in range(0, len(m), 2))
