"""Arma el informe para pedir ayuda. No lo manda a ningún lado: solo devuelve el texto."""
import time

from . import VERSION, apagones, cambios, componentes, datos, problemas, qr
from .datos import NoSePudo, correr
from .idioma import _
from .tapar import tapar

# parte: (título, explicación, marcada de fábrica)
PARTES = {
    'equipo': (_('Tu PC'), _('Modelo, procesador, gráfica, memoria y disco'), True),
    'servicios': (_('Servicios que fallaron'), _('Con sus últimos mensajes'), True),
    'cierres': (_('Programas que se cerraron solos'), _('En los últimos 30 días'), True),
    'apagones': (_('Apagones de golpe'), _('Cuándo y qué pasaba, sin los mensajes'), True),
    'cambios': (_('Qué cambió'), _('Lo que se instaló o actualizó en las últimas dos semanas'), False),
    'componentes': (_('Componentes'), _('BIOS, batería, temperaturas, USB y piezas con su controlador'), False),
    'diario': (_('Errores del sistema'), _('Puede mencionar archivos, programas o páginas que usas'), False),
}


def fecha(t):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(t))


def cuantas(c):
    return _('{veces}, la última el {fecha}').format(veces=datos.veces(len(c.fechas)), fecha=fecha(c.fechas[0]))


def _bloque(texto):
    # GitHub no acepta más de 65 536 caracteres, y una sola línea del diario puede traer miles.
    # Se tapa antes de cortar: media clave ya no parece una clave.
    lineas = [x if len(x) <= 300 else x[:300] + '…' for x in tapar(texto.strip()).replace('```', "'''").splitlines()]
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


def _apagones():
    return [f'- {fecha(a.fecha)}: {a.motivo}' for a in apagones.todos()]


def resumen_de(lista, cuantos=20):
    """['firefox 140 (actualizado)', …, 'y 12 más']"""
    salida = [f'{c.paquete} {c.version} ({c.accion})' for c in lista[:cuantos]]
    return salida + ([_('y {n} más').format(n=len(lista) - cuantos)] if len(lista) > cuantos else [])


def _cambios():
    dias, faltan = cambios.por_dia(14)
    return [*(f'- {d.fecha}: ' + '; '.join(d.hechos + resumen_de(d.cambios)) for d in dias),
            *(f'- {x}' for x in faltan)]


def resumen():
    """Lo esencial, corto para que quepa en un código QR. También va tapado."""
    encontrados, no_revisado = problemas.revisar()     # van primero: si no cabe todo, se corta lo de abajo
    lineas = [f'- {p.titulo}' for p in encontrados] or [
        _('No encontré problemas') + ('. ' + _('En lo que pude revisar.') if no_revisado else '')]
    lineas += [f'{k}: {v}' for k, v in datos.sistema() + datos.equipo()]
    texto = tapar('\n'.join(lineas))
    if len(texto.encode()) > qr.LIMITE:
        texto = texto.encode()[:qr.LIMITE - 3].decode(errors='ignore') + '…'
    return texto


def _componentes():
    return [x for titulo, filas in componentes.todo()
            for x in (f'### {titulo}', *(f'- {k}: {v}' if v else f'- {k}' for k, v in filas))]


def _diario():
    datos.pedir_diario()
    return _bloque(correr('journalctl', '-q', '-b', '-p', 'err', '-n', '80', '--no-pager', '--no-hostname',
                          '-o', 'short-monotonic'))


def crear(partes):
    armar = {'equipo': lambda: [f'- {k}: {v}' for k, v in datos.equipo()],
             'servicios': _servicios, 'cierres': _cierres,
             'apagones': _apagones, 'cambios': _cambios, 'componentes': _componentes, 'diario': _diario}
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
