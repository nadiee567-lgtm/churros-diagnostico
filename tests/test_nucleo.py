import json
import unittest
from collections import namedtuple
from unittest import mock

from churros_diagnostico import datos, informe, problemas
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
                                    ('|/usr/lib/systemd/systemd-coredump %P', False, False), ('core', True, False)):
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


class Informe(unittest.TestCase):
    def test_sin_systemd_sale_igual_y_lo_dice(self):
        with mock.patch.object(datos, 'correr', side_effect=NoSePudo('sin systemd')), \
                mock.patch.object(informe, 'correr', side_effect=NoSePudo('sin systemd')):
            texto = informe.crear(set(informe.PARTES))
        self.assertEqual(texto.count('No se pudo leer. sin systemd'), 3)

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
        with mock.patch.object(informe, 'correr', return_value='token=abc123 y ```\n' + 'z' * 9999):
            texto = informe.crear({'diario'})
        self.assertNotIn('abc123', texto)
        self.assertNotIn('## Tu PC', texto)
        self.assertEqual(texto.count('```'), 2)
        self.assertLess(len(texto), 2000)
