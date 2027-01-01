"""Las piezas de la PC: placa, batería, temperaturas y lo conectado por dentro y por USB."""
import glob
import os
import re
from collections import namedtuple

from .datos import NoSePudo, correr, leer
from .idioma import _

# Lo que de verdad se nota si no tiene controlador. El resto del PCI (puentes, sensores…) suele ir sin uno.
CLASES = {'02': _('Red'), '03': _('Gráfica'), '0401': _('Sonido'), '0403': _('Sonido'), '01': _('Disco')}
SENSORES = {'coretemp': _('Procesador'), 'k10temp': _('Procesador'), 'zenpower': _('Procesador'),
            'cpu_thermal': _('Procesador'), 'amdgpu': _('Gráfica'), 'nouveau': _('Gráfica'),
            'nvme': _('Disco'), 'drivetemp': _('Disco')}

Pieza = namedtuple('Pieza', 'nombre tipo controlador ids importante')
Temperatura = namedtuple('Temperatura', 'nombre grados limite')     # limite: 0 si el sensor no lo dice


def _con_id(texto):
    """'Iris Xe [9a49]' -> ('Iris Xe', '9a49')"""
    m = re.fullmatch(r'(.*?)\s*\[([0-9a-f]{4})\]', texto)
    return m.groups() if m else (texto, '')


def pci():
    piezas = []
    for bloque in correr('lspci', '-vmmknn').split('\n\n'):
        d = dict(reversed([x.split(':\t', 1) for x in bloque.splitlines() if ':\t' in x]))   # gana la primera
        if 'Class' not in d:
            continue
        clase, codigo = _con_id(d['Class'])
        marca, id_marca = _con_id(d.get('Vendor', ''))
        nombre, id_nombre = _con_id(d.get('Device', ''))
        tipo = CLASES.get(codigo) or CLASES.get(codigo[:2])
        piezas.append(Pieza(f'{marca} {nombre}'.strip(), tipo or clase, d.get('Driver', ''),
                            f'{id_marca}:{id_nombre}', bool(tipo)))
    return sorted(piezas, key=lambda p: not p.importante)


def _nombres_usb():
    try:
        return dict(re.findall(r'ID ([0-9a-f]{4}:[0-9a-f]{4}) (.+)', correr('lsusb')))
    except NoSePudo:
        return {}       # usbutils es opcional: casi todo trae su nombre


def usb():
    raiz = '/sys/bus/usb/devices'
    if not os.path.isdir(raiz):
        raise NoSePudo(_('Esta PC no enseña sus puertos USB.'))
    piezas, nombres = [], _nombres_usb()
    for d in sorted(glob.glob(f'{raiz}/*')):
        ids = f'{leer(f"{d}/idVendor")}:{leer(f"{d}/idProduct")}'
        if ids == ':' or leer(f'{d}/bDeviceClass') == '09':
            continue        # es una parte de otro aparato, o un concentrador
        nombre = f'{leer(f"{d}/manufacturer")} {leer(f"{d}/product")}'.strip() or nombres.get(ids, '').strip() or _('Sin nombre')
        usados = {os.path.basename(os.path.realpath(x)) for x in glob.glob(f'{d}:*/driver')}
        piezas.append(Pieza(nombre, 'USB', ', '.join(sorted(usados)), ids, False))
    return piezas


def bateria():
    """(porcentaje de la capacidad de fábrica, cargas) de la batería de la PC, o None si no tiene."""
    for b in sorted(glob.glob('/sys/class/power_supply/*')):
        if leer(f'{b}/type') != 'Battery' or leer(f'{b}/scope') == 'Device':
            continue        # el cargador, o la pila de un ratón
        for que in ('energy', 'charge'):
            hoy, nueva = leer(f'{b}/{que}_full'), leer(f'{b}/{que}_full_design')
            if hoy.isdigit() and nueva.isdigit() and int(nueva):
                return min(100, round(100 * int(hoy) / int(nueva))), leer(f'{b}/cycle_count')
    return None


def muy_caliente(t):
    return t.limite >= 50 and t.grados >= t.limite - 3      # menos de 50 °C no es un límite creíble


def temperaturas():
    """La más alta de cada pieza conocida, pero gana la que llegó a su límite aunque otra marque más."""
    salida = {}
    for h in glob.glob('/sys/class/hwmon/hwmon*'):
        nombre = SENSORES.get(leer(f'{h}/name'))
        for f in glob.glob(f'{h}/temp*_input') if nombre else ():
            grados, limite = leer(f), leer(f.replace('_input', '_crit'))
            if not grados.isdigit():
                continue
            t = Temperatura(nombre, round(int(grados) / 1000), round(int(limite) / 1000) if limite.isdigit() else 0)
            salida[nombre] = max(salida.get(nombre, t), t, key=lambda x: (muy_caliente(x), x.grados))
    return [salida[k] for k in sorted(salida, reverse=True)]


def _duracion(segundos):
    minutos = int(segundos) // 60
    dias, horas, minutos = minutos // 1440, minutos // 60 % 24, minutos % 60
    texto = _('{dias} d {horas} h') if dias else _('{horas} h {minutos} min')
    return texto.format(dias=dias, horas=horas, minutos=minutos)


def _arranque():
    m = re.search(r'= (.+?)\s*$', correr('systemd-analyze', 'time').splitlines()[0])
    return re.sub(r'(\d+)\.\d+s', r'\1 s', m[1]).replace('min', ' min') if m else ''


def _arranque_seguro():
    if not os.path.isdir('/sys/firmware/efi'):
        return _('No disponible')
    for f in glob.glob('/sys/firmware/efi/efivars/SecureBoot-*'):
        try:
            with open(f, 'rb') as x:
                return _('Activado') if x.read()[-1:] == b'\1' else _('Desactivado')
        except OSError:
            break
    return ''


def placa():
    dmi = '/sys/class/dmi/id/'
    try:
        arranque = _arranque()
    except NoSePudo:        # todavía no termina de arrancar, o no hay systemd
        arranque = ''
    fecha = re.sub(r'(\d\d)/(\d\d)/(\d{4})', r'\3-\1-\2', leer(dmi + 'bios_date'))     # viene como mes/día/año
    filas = [(_('Placa'), f'{leer(dmi + "board_vendor")} {leer(dmi + "board_name")}'.strip()),
             ('BIOS', f'{leer(dmi + "bios_vendor")} {leer(dmi + "bios_version")}'.strip()),
             (_('Fecha del BIOS'), fecha), (_('Arranque seguro'), _arranque_seguro()),
             (_('Tardó en arrancar'), arranque),
             (_('Encendida desde hace'), _duracion(float(leer('/proc/uptime').split()[0])))]
    if pila := bateria():
        filas.append((_('Batería'), _('Conserva {n} % de su capacidad de fábrica').format(n=pila[0])
                      + (_(', {n} cargas').format(n=pila[1]) if pila[1] not in ('', '0') else '')))
    filas += [(_('Temperatura: {pieza}').format(pieza=t.nombre.lower()), f'{t.grados} °C') for t in temperaturas()]
    return [(k, v or _('No se pudo leer')) for k, v in filas]


def _filas(piezas):
    def con(p):
        return _('controlador {nombre}').format(nombre=p.controlador) if p.controlador else _('sin controlador propio')
    return [(p.nombre, f'{p.tipo} · {con(p)} · {p.ids}') for p in piezas] or [(_('Nada'), '')]


def todo():
    """[(título, filas)]. Lo que no se pudo leer lo dice en su propia fila."""
    salida = []
    for titulo, f in ((_('Placa y estado'), placa), (_('Conectado por USB'), lambda: _filas(usb())),
                      (_('Dentro de la PC'), lambda: _filas(pci()))):
        try:
            salida.append((titulo, f()))
        except NoSePudo as e:
            salida.append((titulo, [(_('No se pudo leer'), str(e))]))
    return salida
