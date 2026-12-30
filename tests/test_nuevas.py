"""Qué cambió, apagones, historial, comparar y código QR."""
import os
import tempfile
import time
import unittest
from unittest import mock

from churros_diagnostico import apagones, cambios, comparar, componentes, datos, guardado, historial, informe, qr
from churros_diagnostico.datos import NoSePudo

DIA = 86400

DPKG = """2026-12-24 10:00:00 startup archives unpack
2026-12-24 10:00:01 upgrade libgtk-4-1:amd64 4.18.5-1 4.18.6-1
2026-12-24 10:00:02 status installed libgtk-4-1:amd64 4.18.6-1
2026-12-24 10:00:03 install vlc:amd64 <none> 3.0.21-1
2026-12-25 11:00:00 remove aspell:amd64 0.60-1 <none>
"""
PACMAN = """[2026-12-24T10:00:00-0600] [PACMAN] Running 'pacman -Syu'
[2026-12-24T10:00:01-0600] [ALPM] upgraded linux (6.18.1-1 -> 6.18.2-1)
[2026-12-24T10:00:02-0600] [ALPM] installed vlc (3.0.21-1)
"""


def nucleo(*mensajes, hace=10):
    return [(1000 - hace, 'kernel', m) for m in mensajes] + [(1000, 'app', 'fin')]


class Apagones(unittest.TestCase):
    def motivo(self, lineas):
        return apagones.explicar(lineas)[0]

    def test_motivos(self):
        for mensaje, palabra in (
                ('PM: suspend entry (s2idle)', 'suspendida'), ('PM: hibernation: hibernation entry', 'suspendida'),
                ('Out of memory: Killed process 7 (x)', 'memoria'), ('i915: GPU HANG: ecode 12', 'gráfica'),
                ('thermal thermal_zone0: critical temperature reached', 'calentó'),
                ('blk_update_request: I/O error, dev sda', 'disco'), ('Kernel panic - not syncing', 'sistema'),
                ('usb 1-1: new device', 'pista')):
            with self.subTest(mensaje):
                self.assertIn(palabra, self.motivo(nucleo(mensaje)))

    def test_si_desperto_no_fue_la_suspension(self):
        self.assertIn('pista', self.motivo(nucleo('PM: suspend entry (deep)', 'PM: suspend exit')))

    def test_no_culpa_a_lo_viejo_ni_a_otros_programas(self):
        self.assertIn('pista', self.motivo(nucleo('Out of memory: Killed process 7 (x)', hace=900)))
        self.assertIn('pista', self.motivo([(1, 'falco', 'critical temperature Kernel panic')]))
        self.assertIn('pista', self.motivo([]))


class Cambios(unittest.TestCase):
    def test_dpkg_y_pacman(self):
        a, b, c = cambios.de_dpkg(DPKG)
        self.assertEqual((a.accion, a.paquete, a.version), ('actualizado', 'libgtk-4-1', '4.18.6-1'))
        self.assertEqual((b.accion, b.version, c.accion, c.version), ('instalado', '3.0.21-1', 'quitado', '0.60-1'))
        a, b = cambios.de_pacman(PACMAN)
        self.assertEqual((a.accion, a.paquete, a.version), ('actualizado', 'linux', '6.18.2-1'))
        self.assertEqual(time.gmtime(a.fecha)[:5], (2026, 12, 24, 16, 0))

    def test_lo_sospechoso_primero(self):
        lista = [cambios.Cambio(5, 'x', p, '1') for p in ('aspell', 'mesa-vulkan-drivers', 'vlc')]
        self.assertEqual([c.paquete for c in cambios.importantes_primero(lista, 'vlc')],
                         ['vlc', 'mesa-vulkan-drivers', 'aspell'])

    def test_antes_de(self):
        ahora = time.time()
        lista = [cambios.Cambio(ahora - d * DIA, 'x', str(d), '1') for d in (1, 5, 6)]
        with mock.patch.object(cambios, 'paquetes', return_value=lista) as p:
            self.assertEqual([c.paquete for c in cambios.antes_de(ahora - 4 * DIA)], ['5', '6'])
        self.assertAlmostEqual(p.call_args[0][0], 7, places=2)

    def test_por_dia_dice_lo_que_falta(self):
        ayer = time.time() - DIA
        cierre = datos.Cierre('vlc', '', '', [ayer, ayer], '')
        with mock.patch.object(datos, 'cierres', return_value=[cierre]), \
                mock.patch.object(apagones, 'golpes', side_effect=NoSePudo('sin permiso')), \
                mock.patch.object(cambios, 'paquetes', return_value=[cambios.Cambio(ayer, 'x', 'vlc', '1')]):
            (d,), faltan = cambios.por_dia()
        self.assertEqual((d.hechos, len(d.cambios), faltan), (['vlc se cerró 2 veces'], 1, ['sin permiso']))


class ConCarpeta(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.dict(os.environ, XDG_STATE_HOME=d.name)
        p.start()
        self.addCleanup(p.stop)


class Guardado(ConCarpeta):
    def test_va_y_vuelve_y_es_privado(self):
        self.assertIsNone(guardado.leer('a.json'))
        guardado.escribir('a.json', {'ñ': 1})
        self.assertEqual(guardado.leer('a.json'), {'ñ': 1})
        self.assertEqual(os.stat(guardado.carpeta() / 'a.json').st_mode & 0o077, 0)
        self.assertEqual(os.listdir(guardado.carpeta()), ['a.json'])

    def test_no_le_escribe_encima_a_uno_danado(self):
        guardado.escribir(historial.ARCHIVO, [])
        archivo = guardado.carpeta() / historial.ARCHIVO
        archivo.write_text('{roto')
        with self.assertRaises(NoSePudo):
            historial.anotar()
        self.assertEqual(archivo.read_text(), '{roto')

    def test_sin_permiso_para_guardar(self):
        with mock.patch.object(guardado.tempfile, 'mkstemp', side_effect=PermissionError(13, 'no')), \
                self.assertRaises(NoSePudo):
            guardado.escribir('a.json', 1)


class Historial(ConCarpeta):
    def puntos(self, *datos_):
        return [{'fecha': d * DIA, 'libre': libre, 'bateria': pila} for d, libre, pila in datos_]

    def test_un_punto_por_dia(self):
        with mock.patch.object(componentes, 'bateria', return_value=(88, '194')):
            historial.anotar()
            self.assertEqual(len(historial.anotar()), 1)
            with mock.patch.object(historial.time, 'time', return_value=time.time() + DIA):
                self.assertEqual([p['bateria'] for p in historial.anotar()], [88, 88])

    def test_bateria(self):
        self.assertEqual(historial.bateria_baja(self.puntos((0, 1, 90), (20, 1, 82))), 8)
        self.assertEqual(historial.bateria_baja(self.puntos((0, 1, 90), (3, 1, 82))), 0)       # muy pronto
        self.assertEqual(historial.bateria_baja(self.puntos((0, 1, None), (20, 1, None))), 0)

    def test_disco(self):
        self.assertEqual(historial.dias_para_llenarse(self.puntos((0, 100, 1), (10, 50, 1))), 10)
        for p in (((0, 100, 1),), ((0, 100, 1), (2, 50, 1)), ((0, 50, 1), (10, 100, 1))):
            self.assertIsNone(historial.dias_para_llenarse(self.puntos(*p)))

    def test_sin_diario_avisa_igual_de_lo_demas(self):
        puntos = self.puntos((0, 100, 90), (20, 50, 80))
        with mock.patch.object(historial, 'anotar', return_value=puntos), \
                mock.patch.object(historial, 'arranques', side_effect=NoSePudo('sin permiso')):
            self.assertEqual(len(informe.problemas.tendencias()), 2)
            self.assertIn('sin permiso', [s.resumen for s in historial.series()[0]])

    def test_arranque(self):
        self.assertEqual(historial.arranque_lento([20] * 10 + [50] * 3), (20, 50))
        self.assertIsNone(historial.arranque_lento([20] * 10 + [50]))       # uno lento no quiere decir nada
        self.assertIsNone(historial.arranque_lento([20, 50, 50, 50]))


class Comparar(ConCarpeta):
    def test_diferencias(self):
        a = {'fecha': 1, 'paquetes': {'vlc': '1', 'mesa': '1', 'aspell': '1'}, 'usb': {'1:2': 'Ratón'}, 'fallos': None}
        b = {'fecha': 2, 'paquetes': {'vlc': '2', 'mesa': '2', 'gimp': '3'}, 'usb': {}, 'fallos': {'x': 'falla'}}
        self.assertEqual(comparar.diferencias(a, a), [])
        self.assertEqual(comparar.diferencias(a, b), [
            ('Conectado por USB', [('Ratón', 'Ya no está')]),
            ('Programas instalados', [('mesa', 'Antes 1, ahora 2'), ('aspell', 'Ya no: 1'), ('gimp', 'Nuevo: 3'),
                                      ('vlc', 'Antes 1, ahora 2')])])

    def test_guardar_y_comparar(self):
        self.assertIsNone(comparar.comparar())
        partes = {k: (t, lambda: {'a': 'b'}) for k, (t, _) in comparar.PARTES.items()}
        with mock.patch.dict(comparar.PARTES, partes):
            comparar.guardar()
            self.assertEqual(comparar.comparar()[1], [])


class Qr(unittest.TestCase):
    def setUp(self):
        try:
            qr._biblioteca()
        except NoSePudo as e:
            self.skipTest(str(e))

    def test_forma(self):
        m = qr.matriz('hola ñ')
        n = len(m)
        self.assertTrue(all(len(f) == n for f in m) and (n - 8 - 17) % 4 == 0)
        self.assertFalse(any(m[0]) or any(f[0] for f in m))
        self.assertEqual([m[4][x] for x in range(4, 13)], [True] * 7 + [False, m[4][12]])      # esquina de un QR
        self.assertEqual(len(qr.para_terminal('hola').splitlines()), (len(qr.matriz('hola')) + 1) // 2)

    def test_limites(self):
        qr.matriz('x' * qr.LIMITE)
        for t in ('', 'x' * (qr.LIMITE + 1), 'ñ' * qr.LIMITE):
            with self.assertRaises(NoSePudo):
                qr.matriz(t)

    def test_el_resumen_cabe_y_va_tapado(self):
        p = informe.problemas.Problema('Falló token=abc123 ' + 'ñ' * 900, '')
        with mock.patch.object(informe.problemas, 'revisar', return_value=([p], [])):
            texto = informe.resumen()
        self.assertNotIn('abc123', texto)
        qr.matriz(texto)
