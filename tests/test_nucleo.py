import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import namedtuple
from unittest import mock

from churros_diagnostico import actividad, apagones, componentes, datos, informe, problemas
from churros_diagnostico.datos import NoSePudo

Disco = namedtuple('Disco', 'total used free')


def linea(exe='/usr/bin/x', comm='x', senal='SIGSEGV', t=2_000_000, mensaje='m'):
    return json.dumps({'COREDUMP_EXE': exe, 'COREDUMP_COMM': comm, 'COREDUMP_SIGNAL_NAME': senal,
                       'COREDUMP_TIMESTAMP': str(t), 'MESSAGE': mensaje, '__REALTIME_TIMESTAMP': '1000000'})


class Datos(unittest.TestCase):
    def test_junta_los_cierres_de_un_programa(self):
        a, b = datos.agrupar([linea(t=9_000_000), linea(t=3_000_000), linea('/usr/bin/y', 'y', 'SIGABRT')])
        self.assertEqual((a.programa, a.fechas), ('x', [9.0, 3.0]))
        self.assertEqual((b.programa, b.senal), ('y', 'SIGABRT'))

    def test_dice_la_app_y_no_python(self):
        r = datos.agrupar([linea('/usr/bin/python3.13', 'showtime'), linea('/usr/bin/python3.13', 'otra')])
        self.assertEqual([c.programa for c in r], ['showtime', 'otra'])

    def test_campos_raros_del_diario(self):
        d = json.dumps({'COREDUMP_EXE': list('/opt/ñu'.encode()), 'MESSAGE': ['uno', 'dos'],
                        '__REALTIME_TIMESTAMP': '5000000'})
        c, = datos.agrupar([d])
        self.assertEqual((c.programa, c.mensaje, c.fechas), ('ñu', 'uno', [5.0]))
        self.assertIn('No reconozco', datos.causa(c))

    def test_sin_datos(self):
        c, = datos.agrupar(['{"__REALTIME_TIMESTAMP": "1000000"}'])
        self.assertEqual(c.programa, 'desconocido')

    def test_correr_distingue_no_se_pudo(self):
        for orden in (['no-existe-este-programa'], ['false'], ['sleep', '5']):
            with self.subTest(orden), self.assertRaises(NoSePudo):
                datos.correr(*orden, espera=0.2)

    def test_registro_de_cierres(self):
        for patron, hay, espera in (('|/usr/lib/systemd/systemd-coredump %P', True, True),
                                    ('|/usr/lib/systemd/systemd-coredump %P', False, False), ('core', True, False),
                                    ('@@/run/systemd/coredumpd/kernel', True, True)):
            with mock.patch.object(datos, 'leer', return_value=patron), \
                    mock.patch.object(datos.os.path, 'exists', return_value=hay):
                self.assertIs(datos.se_registran_cierres(), espera)


def discos(**objetos):
    return json.dumps({'data': [{k: {'org.freedesktop.UDisks2.' + i: {n: {'data': x} for n, x in v.items()}
                                     for i, v in o.items()} for k, o in objetos.items()}]})


class Problemas(unittest.TestCase):
    def con(self, salida):
        return mock.patch.object(problemas, 'correr', return_value=salida)

    def espacio(self, total, libre):
        with mock.patch.object(problemas.shutil, 'disk_usage', return_value=Disco(total, total - libre, libre)):
            return problemas.espacio()

    def test_espacio(self):
        self.assertEqual(self.espacio(500e9, 60e9), [])
        self.assertEqual(self.espacio(2e12, 100e9), [])     # 5 % de un disco enorme es de sobra
        p, = self.espacio(100e9, 5e9)                       # / y /home son el mismo: un solo aviso
        self.assertFalse(p.grave)
        self.assertTrue(self.espacio(100e9, 5e8)[0].grave)

    def test_disco_que_falla(self):
        bien = {'Drive.Ata': {'SmartUpdated': 9, 'SmartFailing': False}}
        with self.con(discos(a=bien)):
            self.assertEqual(problemas.salud_del_disco(), [])
        with self.con(discos(a=bien, b={'Drive': {'Model': 'Z'}, 'NVMe.Controller': {
                'SmartUpdated': 9, 'SmartCriticalWarning': ['spare']}})):
            p, = problemas.salud_del_disco()
            self.assertTrue(p.grave and 'Z' in p.titulo)
        with self.con(discos(a={'Drive.Ata': {'SmartUpdated': 0, 'SmartFailing': False}})), \
                self.assertRaises(NoSePudo):
            problemas.salud_del_disco()

    def test_una_revision_rota_no_esconde_a_las_demas(self):
        def rota():
            raise ValueError('x')

        def sin_programa():
            raise NoSePudo('falta')
        grave = problemas.Problema('g', '', True)
        with mock.patch.dict(problemas.REVISIONES, {
                'a': rota, 'b': sin_programa, 'c': lambda: [problemas.Problema('n', ''), grave]}, clear=True):
            encontrados, no_revisado = problemas.revisar()
        self.assertEqual(encontrados[0], grave)
        self.assertEqual([n for n, _ in no_revisado], ['a', 'b'])

    def test_cierres_repetidos_solo_de_esta_semana(self):
        ahora = problemas.time.time()
        c = datos.Cierre('x', '', '', [ahora, ahora - 9, ahora - 30 * 86400], '')
        with mock.patch.object(problemas, 'cierres', return_value=[c]):
            self.assertEqual(problemas.cierres_repetidos(), [])
            c.fechas.append(ahora - 99)
            self.assertEqual(len(problemas.cierres_repetidos()), 1)


    def test_sin_permiso_no_dice_que_todo_esta_bien(self):
        with mock.patch.object(datos, 'correr', return_value=''), \
                mock.patch.object(apagones, 'correr', side_effect=AssertionError):
            for f in (problemas.memoria_agotada, problemas.apagones_de_golpe, informe._diario):
                with self.subTest(f.__name__), self.assertRaises(NoSePudo):
                    f()

    def test_memoria(self):
        for libre, avisos in ((50, 0), (5, 1)):
            with mock.patch.object(problemas, 'leer', return_value=f'MemTotal: 100 kB\nMemAvailable: {libre} kB'):
                self.assertEqual(len(problemas.memoria()), avisos)
        with mock.patch.object(problemas, 'leer', return_value=''), self.assertRaises(NoSePudo):
            problemas.memoria()

    def test_memoria_agotada(self):
        texto = ('Out of memory: Killed process 71 (Web (x) Co) total-vm:1kB, anon-rss:2kB\n'
                 'Killed /user.slice/app-juego.scope due to memory pressure for /user.slice\nusb 1-1: error')
        with mock.patch.object(problemas, 'pedir_diario'):
            with self.con(texto):
                p, = problemas.memoria_agotada()
            with self.con('usb 1-1: error'):
                self.assertEqual(problemas.memoria_agotada(), [])
        self.assertIn('2 veces', p.titulo)
        self.assertIn('app-juego.scope', p.consejo)

    def test_apagones(self):
        t = int(problemas.time.time() * 1e6)
        dia = int(86400e6)
        arranques = json.dumps([
            {'index': i, 'boot_id': b, 'last_entry': t - hace * dia}
            for i, b, hace in ((-3, 'viejo', 90), (-2, 'golpe', 2), (-1, 'limpio', 1), (0, 'ahora', 0))])
        with mock.patch.object(apagones, 'pedir_diario'):
            with mock.patch.object(apagones, 'correr', side_effect=[arranques, 'limpio\n']):
                self.assertEqual([b for b, _ in apagones.golpes()], ['golpe'])
            with mock.patch.object(apagones, 'correr', side_effect=[arranques, 'limpio\ngolpe\n']):
                self.assertEqual(apagones.golpes(), [])
        with mock.patch.object(apagones, 'todos', return_value=[apagones.Apagon(1e9, 'Porque sí.', '', [])] * 2):
            p, = problemas.apagones_de_golpe()
        self.assertTrue('2 veces' in p.titulo and 'Porque sí.' in p.consejo)

    def test_piezas(self):
        t = componentes.Temperatura
        with mock.patch.object(componentes, 'temperaturas', return_value=[
                t('Procesador', 98, 100), t('Disco', 99, 0), t('Gráfica', 50, 100)]):
            self.assertEqual(len(problemas.temperatura()), 1)       # sin límite conocido no se inventa
        for pila, avisos in ((None, 0), ((88, '194'), 0), ((40, ''), 1)):
            with mock.patch.object(componentes, 'bateria', return_value=pila):
                self.assertEqual(len(problemas.bateria()), avisos)
        with self.con('NTP=no\nNTPSynchronized=no'):
            self.assertEqual(len(problemas.hora()), 1)
        for estado, avisos in (('full', 0), ('portal', 1), ('none', 1)):
            with self.con(estado + '\n'):
                self.assertEqual(len(problemas.conexion()), avisos)
        with self.con('unknown'), self.assertRaises(NoSePudo):
            problemas.conexion()


LSPCI = """Slot:\t00:00.0
Class:\tHost bridge [0600]
Vendor:\tIntel Corporation [8086]
Device:\tPuente [9a14]

Slot:\t00:14.3
Class:\tNetwork controller [0280]
Vendor:\tIntel Corporation [8086]
Device:\tWi-Fi [AX201] [a0f0]
Driver:\tiwlwifi
Module:\tiwlwifi
Module:\totro

Slot:\t01:00.0
Class:\t3D controller [0302]
Vendor:\tNVIDIA Corporation [10de]
Device:\tDevice [2684]
"""


class Componentes(unittest.TestCase):
    def test_solo_avisa_de_piezas_que_importan(self):
        with mock.patch.object(componentes, 'correr', return_value=LSPCI):
            piezas, avisos = componentes.pci(), problemas.controladores()
        self.assertEqual([p.tipo for p in piezas], ['Red', 'Gráfica', 'Host bridge'])
        self.assertEqual((piezas[0].nombre, piezas[0].controlador, piezas[0].ids),
                         ('Intel Corporation Wi-Fi [AX201]', 'iwlwifi', '8086:a0f0'))
        self.assertEqual(len(avisos), 1)
        self.assertIn('NVIDIA', avisos[0].titulo)

    def test_en_esta_pc_no_se_cae(self):
        self.assertEqual([t for t, _ in componentes.todo()], ['Placa y estado', 'Conectado por USB', 'Dentro de la PC'])

    def test_duracion(self):
        self.assertEqual([componentes._duracion(s) for s in (59, 3700, 90000)], ['0 h 0 min', '1 h 1 min', '1 d 1 h'])


class Actividad(unittest.TestCase):
    def test_mide(self):
        memoria, procesador = actividad.medir(0.3)
        self.assertTrue(memoria and all(v >= 0 for _, v in memoria))
        self.assertLessEqual(sum(v for _, v in procesador), 101)

    def test_nombre_de_un_guion_sin_ensenar_codigo(self):
        with tempfile.TemporaryDirectory() as d:
            with open(f'{d}/mi-app.py', 'w') as f:
                f.write('print(1, flush=True); input()')
            for args, espera in (([f'{d}/mi-app.py', '--token=abc123'], 'mi-app.py'),
                                 (['-W', 'ignore', f'{d}/mi-app.py'], 'mi-app.py'),
                                 (['-c', 'print(1, flush=True); input("/abc123")'], os.path.basename(os.path.realpath(sys.executable)))):
                with subprocess.Popen([sys.executable, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
                    p.stdout.readline()
                    self.assertEqual(actividad._nombre(str(p.pid), 'x'), espera)
                    p.communicate(b'\n')


class Informe(unittest.TestCase):
    def test_sin_systemd_sale_igual_y_lo_dice(self):
        with mock.patch.object(datos, 'correr', side_effect=NoSePudo('sin systemd')), \
                mock.patch.object(informe, 'correr', side_effect=NoSePudo('sin systemd')), \
                mock.patch.object(apagones, 'correr', side_effect=NoSePudo('sin systemd')):
            texto = informe.crear(set(informe.PARTES))
        self.assertEqual(texto.count('No se pudo leer. sin systemd'), 4)
        self.assertIn('## Componentes', texto)

    def test_la_traza_entra_tapada(self):
        # Formato de systemd-coredump cuando sí pudo guardar el volcado.
        mensaje = ('Process 7 (x) of user 1000 dumped core.\n\nStack trace of thread 7:\n'
                   '#0  0x00007f3a1c2b4d5e raise (libc.so.6 + 0x3f)\n#1  0x1 n/a (/opt/token=abc123/x + 0x1)')
        c = datos.Cierre('x', '/usr/bin/x', 'SIGSEGV', [1.0], mensaje)
        with mock.patch.object(datos, 'cierres', return_value=[c]), \
                mock.patch.object(datos, 'paquete', return_value='xpaq'):
            texto = informe.crear({'cierres'})
        self.assertIn('#0  0x00007f3a1c2b4d5e raise (libc.so.6 + 0x3f)', texto)
        self.assertIn('x (xpaq): una vez', texto)
        self.assertNotIn('abc123', texto)

    def test_solo_lo_elegido_y_tapado(self):
        with mock.patch.object(datos, 'pedir_diario'), \
                mock.patch.object(informe, 'correr', return_value='token=abc123 y ```\n' + 'z' * 9999):
            texto = informe.crear({'diario'})
        self.assertNotIn('abc123', texto)
        self.assertNotIn('## Tu PC', texto)
        self.assertEqual(texto.count('```'), 2)
        self.assertLess(len(texto), 2000)
