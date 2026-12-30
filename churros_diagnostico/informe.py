"""Arma el informe para pedir ayuda. No lo manda a ningún lado: solo devuelve el texto."""
import time

from . import VERSION, componentes, datos
from .datos import NoSePudo, correr
from .idioma import _
from .tapar import tapar

# parte: (título, explicación, marcada de fábrica)
PARTES = {
    'equipo': (_('Tu PC'), _('Modelo, procesador, gráfica, memoria y disco'), True),
    'servicios': (_('Servicios que fallaron'), _('Con sus últimos mensajes'), True),
    'cierres': (_('Programas que se cerraron solos'), _('En los últimos 30 días'), True),
    'componentes': (_('Componentes'), _('BIOS, batería, temperaturas, USB y piezas con su controlador'), False),
    'diario': (_('Errores del sistema'), _('Puede mencionar archivos, programas o páginas que usas'), False),
}


def fecha(t):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(t))


def cuantas(c):
    return _('{veces}, la última el {fecha}').format(veces=datos.veces(len(c.fechas)), fecha=fecha(c.fechas[0]))


def _bloque(texto):
    # GitHub no acepta más de 65 536 caracteres, y una sola línea del diario puede traer miles.
    lineas = [x if len(x) <= 300 else x[:300] + '…' for x in texto.strip().replace('```', "'''").splitlines()]
    return ['```', *(lineas or [_('(vacío, o tu usuario no puede leerlo)')]), '```']


def _servicios():
    lineas = []
    for usuario in (False, True):
        alcance = ['--user'] if usuario else []
        try:
            fallidos = datos.servicios_con_fallo(usuario)
        except NoSePudo:
            if not usuario:
                raise
            continue        # sin sesión de systemd (por ejemplo, como root)
        # Una app abierta varias veces deja un servicio por cada vez: basta uno.
        for u in list({x['description']: x for x in fallidos}.values())[:10]:
            lineas.append(f'- {u["unit"]}: {u["description"]}')
            lineas += _bloque(correr('journalctl', *alcance, '-q', '-b', '--no-pager', '-o', 'cat', '-n', '8',
                                     '-u', u['unit']))
    return lineas


def _cierres():
    lineas = []
    for c in datos.cierres()[:15]:
        lineas.append(f'- {c.programa} ({datos.paquete(c.ruta) or _("sin paquete")}): {cuantas(c)}, '
                      f'{c.senal or _("señal desconocida")}')
        if '\n' in c.mensaje:       # trae la traza
            lineas += _bloque('\n'.join(c.mensaje.splitlines()[:40]))
    if not datos.se_registran_cierres():
        lineas.append(_('- systemd-coredump no está instalado: los cierres no se registran.'))
    return lineas


def _componentes():
    return [x for titulo, filas in componentes.todo()
            for x in (f'### {titulo}', *(f'- {k}: {v}' if v else f'- {k}' for k, v in filas))]


def _diario():
    datos.pedir_diario()
    return _bloque(correr('journalctl', '-q', '-b', '-p', 'err', '-n', '80', '--no-pager', '--no-hostname',
                          '-o', 'short-monotonic'))


def crear(partes):
    armar = {'equipo': lambda: [f'- {k}: {v}' for k, v in datos.equipo()],
             'servicios': _servicios, 'cierres': _cierres, 'componentes': _componentes, 'diario': _diario}
    lineas = ['## ' + _('Sistema'), *(f'- {k}: {v}' for k, v in datos.sistema())]
    for parte in PARTES:
        if parte not in partes:
            continue
        lineas += ['', f'## {PARTES[parte][0]}']
        try:
            lineas += armar[parte]() or [_('Ninguno.')]
        except NoSePudo as e:
            lineas.append(_('No se pudo leer. {e}').format(e=e))
    return tapar('\n'.join(lineas)) + '\n\n' + _('Hecho con Diagnóstico {version}').format(version=VERSION) + '\n'
