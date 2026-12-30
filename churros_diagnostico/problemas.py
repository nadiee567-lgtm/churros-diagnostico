"""Revisiones. Cada una devuelve una lista de Problema; si no pudo revisar, lanza NoSePudo.

Para agregar otra: escribe la función y ponla en REVISIONES.
"""
import json
import os
import re
import shutil
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

from . import apagones, componentes, historial
from .datos import NoSePudo, cierres, correr, leer, pedir_diario, servicios_con_fallo, tamano, veces
from .idioma import _

Problema = namedtuple('Problema', 'titulo consejo grave', defaults=(False,))


def espacio():
    salida, vistos = [], set()
    for ruta in ('/', '/home', '/boot', '/boot/efi'):
        try:
            d = shutil.disk_usage(ruta)
        except (FileNotFoundError, PermissionError):
            continue        # no hay esa carpeta, o no es para usuarios normales
        if (d.total, d.free) in vistos or not d.total:
            continue        # es el mismo disco que otra ya revisada
        vistos.add((d.total, d.free))
        lleno = d.free / d.total < 0.1
        if ruta.startswith('/boot'):
            if lleno:
                salida.append(Problema(_('Casi no queda espacio en {ruta}').format(ruta=ruta),
                                       _('Quita núcleos viejos antes de actualizar, o la actualización puede fallar.')))
        elif lleno and d.free < 10e9:
            salida.append(Problema(
                _('El disco está casi lleno'), _('Quedan {tamano} en {ruta}. Vacía la papelera y borra lo que '
                'no uses.').format(tamano=tamano(d.free), ruta=ruta), grave=d.free < 1e9))
    return salida


def servicios():
    salida = [Problema(_('Falló el servicio {servicio}').format(servicio=u["description"] or u["unit"]),
                       _('{servicio}. En la app Servicios puedes ver por qué.').format(servicio=u["unit"]))
              for u in servicios_con_fallo()]
    try:
        # Las apps abiertas desde el menú son «servicios» del usuario: sin repetir la misma app.
        propios = sorted({u['description'] or u['unit'] for u in servicios_con_fallo(usuario=True)})
    except NoSePudo:
        propios = []        # sin sesión de systemd (por ejemplo, como root)
    if propios:
        salida.append(Problema(_('Algo de tu sesión terminó con error'), ', '.join(propios)))
    return salida


def salud_del_disco():
    objetos = json.loads(correr(
        'busctl', '--system', '--json=short', 'call', 'org.freedesktop.UDisks2', '/org/freedesktop/UDisks2',
        'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects'))['data'][0]
    salida, con_datos = [], False
    for interfaces in objetos.values():
        def dato(interfaz, nombre):
            return interfaces.get('org.freedesktop.UDisks2.' + interfaz, {}).get(nombre, {}).get('data')
        # SmartUpdated en 0 quiere decir que nadie ha leído el disco todavía.
        if not (dato('Drive.Ata', 'SmartUpdated') or dato('NVMe.Controller', 'SmartUpdated')):
            continue
        con_datos = True
        if dato('Drive.Ata', 'SmartFailing') or dato('NVMe.Controller', 'SmartCriticalWarning'):
            salida.append(Problema(
                _('El disco {modelo} avisa que puede fallar').format(modelo=dato("Drive", "Model") or ""),
                _('Copia ya tus archivos importantes a otro lado. Luego revisa o cambia el disco.'), grave=True))
    if not con_datos:
        raise NoSePudo(_('Ningún disco da datos de su salud (es normal en máquinas virtuales y USB).'))
    return salida


def reinicio():
    modulos = '/usr/lib/modules'
    otros = os.path.isdir(modulos) and os.listdir(modulos)
    if os.path.exists('/run/reboot-required') or (otros and os.uname().release not in otros):
        return [Problema(_('Falta reiniciar'), _('Una actualización termina de aplicarse cuando reinicies la PC.'))]
    return []


def paquetes():
    if not os.path.exists('/var/lib/dpkg/status') or not shutil.which('dpkg'):
        return []           # no es Debian
    if correr('dpkg', '--audit').strip():
        return [Problema(_('Una instalación se quedó a medias'),
                         _('Abre una terminal y corre: sudo dpkg --configure -a'), grave=True)]
    return []


def cierres_repetidos():
    semana = time.time() - 7 * 86400
    return [Problema(_('{programa} se cerró solo {n} veces esta semana').format(programa=c.programa, n=n),
                     _('Actualiza el sistema. Si sigue, crea un informe y repórtalo.'))
            for c in cierres(7) if (n := sum(f > semana for f in c.fechas)) >= 3]


def memoria():
    kb = {k: int(v) for k, v in re.findall(r'^(\w+):\s+(\d+)', leer('/proc/meminfo'), re.M)}
    if not kb.get('MemTotal') or 'MemAvailable' not in kb:
        raise NoSePudo(_('El sistema no dice cuánta memoria queda.'))
    if kb['MemAvailable'] / kb['MemTotal'] < 0.08:
        return [Problema(_('Casi no queda memoria libre'), _('Quedan {tamano}. Cierra '
                         'programas; en «Qué usa más tu PC» ves cuáles gastan más.').format(
                             tamano=tamano(kb['MemAvailable'] * 1024)))]
    return []


def memoria_agotada():
    pedir_diario()
    texto = correr('journalctl', '-q', '--since', '-7d', '--no-pager', '-o', 'cat', '_TRANSPORT=kernel', 'PRIORITY=3',
                   '+', '_SYSTEMD_UNIT=systemd-oomd.service')
    muertos = re.findall(r'Killed process \d+ \((.+?)\)', texto)
    muertos += [x.split('/')[-1] for x in re.findall(r'^Killed (/\S+) due to', texto, re.M)]
    if not muertos:
        return []
    return [Problema(_('La memoria se acabó {veces} esta semana').format(veces=veces(len(muertos))),
                     _('El sistema tuvo que cerrar: {programas}. Usa menos programas a la vez.').format(
                         programas=', '.join(sorted(set(muertos))[:5])))]


def apagones_de_golpe():
    lista = apagones.todos()
    if not lista:
        return []
    return [Problema(_('La PC se apagó de golpe {veces} este mes').format(veces=veces(len(lista))),
                     _('La última, el {fecha}: {motivo} En «Apagones de golpe» ves cada una.').format(
                         fecha=time.strftime('%Y-%m-%d', time.localtime(lista[0].fecha)), motivo=lista[0].motivo))]


def bateria():
    pila = componentes.bateria()
    if pila and pila[0] < 60:
        return [Problema(_('La batería ya está gastada'),
                         _('Conserva {n} % de lo que duraba nueva. Es normal con los años; se puede cambiar.').format(
                             n=pila[0]))]
    return []


def temperatura():
    return [Problema(_('{nombre}: está muy caliente ({grados} °C)').format(nombre=t.nombre, grados=t.grados),
                     _('Destapa las rejillas, quita el polvo y no la uses sobre la cama.'), grave=True)
            for t in componentes.temperaturas() if t.limite > 60 and t.grados >= t.limite - 3]


def controladores():
    return [Problema(_('{tipo}: {nombre} no tiene controlador').format(tipo=p.tipo, nombre=p.nombre),
                     _('Esa pieza no va a funcionar. Actualiza el sistema o pide ayuda con un informe.'))
            for p in componentes.pci() if p.importante and not p.controlador]


def hora():
    d = dict(x.split('=', 1) for x in correr('timedatectl', 'show').splitlines() if '=' in x)
    if d.get('NTP') == 'no':
        return [Problema(_('La hora no se ajusta sola'), _('Con la hora mal, muchas páginas no abren. Activa la hora '
                         'automática en Configuración.'))]
    return []


def conexion():
    """Se lo pregunta a NetworkManager: esta app no se conecta a nada."""
    estado = correr('nmcli', '-t', '-f', 'CONNECTIVITY', 'general').strip()
    if estado == 'unknown':
        raise NoSePudo(_('NetworkManager no sabe si hay internet.'))
    aviso = {'none': (_('No hay red'), _('Conéctate al Wi-Fi o revisa el cable.')),
             'limited': (_('Hay red, pero no internet'), _('Reinicia el módem o prueba con otra red.')),
             'portal': (_('La red pide que inicies sesión'), _('Abre el navegador y sigue los pasos de esa red.'))}
    return [Problema(*aviso[estado])] if estado in aviso else []


def tendencias():
    """Anota el punto de hoy y avisa si algo va empeorando."""
    puntos = historial.anotar()
    salida = []
    if (baja := historial.bateria_baja(puntos)) >= 5:
        salida.append(Problema(_('La batería se está gastando rápido'),
                               _('Perdió {n} puntos de capacidad en los últimos meses.').format(n=baja)))
    dias = historial.dias_para_llenarse(puntos)
    if dias is not None and dias < 30:
        salida.append(Problema(_('El disco se va a llenar'),
                               _('A este paso se llena en {n} días.').format(n=dias)))
    try:
        arranques = [s for _t, s in historial.arranques()]
    except NoSePudo:
        arranques = []      # otras revisiones ya dicen que falta permiso; esto no debe esconder lo de arriba
    if lento := historial.arranque_lento(arranques):
        salida.append(Problema(_('La PC tarda más en arrancar'), _('Antes {antes} s, ahora {ahora} s. En «Qué cambió» '
                               'puedes ver qué se instaló.').format(antes=lento[0], ahora=lento[1])))
    return salida


REVISIONES = {
    _('Espacio en disco'): espacio, _('Servicios'): servicios, _('Salud del disco'): salud_del_disco,
    _('Reinicio pendiente'): reinicio, _('Paquetes'): paquetes, _('Cierres repetidos'): cierres_repetidos,
    _('Memoria'): memoria, _('Memoria agotada'): memoria_agotada, _('Apagones'): apagones_de_golpe,
    _('Batería'): bateria,
    _('Temperatura'): temperatura, _('Controladores'): controladores, _('Hora'): hora, _('Internet'): conexion,
    _('Tendencias'): tendencias,
}


def revisar():
    """Devuelve (problemas, no_revisado). `no_revisado` son pares (revisión, motivo)."""
    problemas, no_revisado = [], []
    with ThreadPoolExecutor() as hilos:
        tareas = {nombre: hilos.submit(f) for nombre, f in REVISIONES.items()}
    for nombre, tarea in tareas.items():
        try:
            problemas += tarea.result()
        except NoSePudo as e:
            no_revisado.append((nombre, str(e)))
        except Exception as e:      # una revisión rota no debe esconder a las demás
            no_revisado.append((nombre, _('Error de Diagnóstico: {error}').format(error=f'{type(e).__name__}: {e}')))
    return sorted(problemas, key=lambda p: not p.grave), no_revisado
