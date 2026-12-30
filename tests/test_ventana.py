"""Usa la ventana como una persona. Con CAPTURAS=/carpeta guarda una imagen de cada pantalla."""
import os
import tempfile
import time
import unittest
from unittest import mock

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, Graphene, Gtk

from churros_diagnostico import datos, informe, problemas
from churros_diagnostico import ventana as v

CAPTURAS = os.environ.get('CAPTURAS')
CIERRE = datos.Cierre('showtime', '/usr/bin/python3.13', 'SIGSEGV', [1.8e9 - i for i in range(7)], 'traza')


def hasta(condicion, segundos=5):
    fin, ctx = time.monotonic() + segundos, GLib.MainContext.default()
    while not condicion():
        if time.monotonic() > fin:
            return False
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)
    return True


def dentro(w, tipo):
    salida, hijo = [], w.get_first_child()
    while hijo:
        salida += ([hijo] if isinstance(hijo, tipo) else []) + dentro(hijo, tipo)
        hijo = hijo.get_next_sibling()
    return salida


@unittest.skipUnless(Gtk.init_check(), 'no hay pantalla')
class Ventana(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Adw.Application(application_id=f'org.churros.diagnostico.p{os.getpid()}')
        cls.app.register(None)

    def abrir(self, encontrados=(), no_revisado=(), cierres=(), registra=True):
        def dar(x):
            if isinstance(x, Exception):
                raise x
            return list(x)
        for objeto, nombre, f in (
                (problemas, 'revisar', lambda: (list(encontrados), list(no_revisado))),
                (datos, 'cierres', lambda *_a: dar(cierres)), (datos, 'se_registran_cierres', lambda: registra),
                (informe, 'crear', lambda partes: 'partes: ' + ' '.join(sorted(partes)))):
            p = mock.patch.object(objeto, nombre, f)
            p.start()
            self.addCleanup(p.stop)
        self.w = v.Ventana(self.app)
        self.addCleanup(self.w.destroy)
        self.w.present()
        self.assertTrue(hasta(lambda: isinstance(self.w.hueco.get_child(), Adw.PreferencesPage)))

    def textos(self):
        return [x for f in dentro(self.w.nav.get_visible_page(), Adw.PreferencesRow)
                for x in (f.get_title(), f.get_subtitle() if hasattr(f, 'get_subtitle') else '')]

    def fila(self, titulo):
        return next(f for f in dentro(self.w.nav.get_visible_page(), Adw.PreferencesRow) if f.get_title() == titulo)

    def foto(self, nombre):
        if not CAPTURAS:
            return
        hasta(lambda: False, 0.6)       # que terminen las animaciones
        ancho, alto = self.w.get_width(), self.w.get_height()
        s = Gtk.Snapshot()
        Gtk.WidgetPaintable(widget=self.w).snapshot(s, ancho, alto)
        t = self.w.get_native().get_renderer().render_texture(s.to_node(), Graphene.Rect().init(0, 0, ancho, alto))
        t.save_to_png(f'{CAPTURAS}/{nombre}.png')

    def test_ensena_problemas_y_lo_no_revisado(self):
        self.abrir([problemas.Problema('El disco <Z> & avisa que puede fallar', 'Copia tus archivos', True),
                    problemas.Problema('Falta reiniciar', 'Reinicia')], [('Salud', 'Falta busctl')], [CIERRE])
        self.foto('principal')
        t = self.textos()
        for x in ('El disco <Z> & avisa que puede fallar', 'Falta reiniciar', 'Falta busctl', 'showtime', 'Procesador'):
            self.assertIn(x, t)
        self.assertNotIn('No encontré problemas', t)

    def test_todo_bien(self):
        self.abrir()
        self.foto('bien')
        self.assertIn('No encontré problemas', self.textos())
        self.assertNotIn('En lo que pude revisar.', self.textos())

    def test_no_dice_que_todo_va_bien_si_no_pudo_mirar(self):
        self.abrir(no_revisado=[('Salud', 'x')], cierres=datos.NoSePudo('sin diario'))
        self.assertIn('En lo que pude revisar.', self.textos())
        self.assertIn('sin diario', self.textos())

    def test_avisa_si_no_se_guardan_los_cierres(self):
        self.abrir(registra=False)
        self.assertIn('Tu PC no está guardando los cierres', self.textos())
        self.assertNotIn('Ninguno', self.textos())

    def test_cierre_con_su_causa(self):
        self.abrir(cierres=[CIERRE])
        self.fila('showtime').emit('activated')
        self.assertTrue(hasta(lambda: self.w.nav.get_visible_page().get_title() == 'showtime'))
        self.foto('cierre')
        self.assertIn(datos.causa(CIERRE), self.textos())
        self.assertTrue(any('y 2 veces más' in t for t in self.textos()))
        self.assertTrue(hasta(lambda: 'Buscando…' not in self.textos()))

    def test_actividad_y_componentes(self):
        self.abrir()
        self.fila('Qué usa más tu PC').emit('activated')
        self.assertTrue(hasta(lambda: 'Medir otra vez' in self.textos()))
        self.foto('actividad')
        self.fila('Medir otra vez').emit('activated')
        self.assertNotIn('Medir otra vez', self.textos())
        self.assertTrue(hasta(lambda: 'Medir otra vez' in self.textos()))
        self.w.nav.pop()
        self.assertTrue(hasta(lambda: 'Componentes' in self.textos()))
        self.fila('Componentes').emit('activated')
        self.assertTrue(hasta(lambda: 'BIOS' in self.textos()))
        self.foto('componentes')
        ancho = self.w.nav.get_visible_page().measure(Gtk.Orientation.HORIZONTAL, -1).minimum
        self.assertLessEqual(ancho, 360)

    def test_informe_se_elige_se_edita_y_se_guarda(self):
        self.abrir()
        self.w.abrir_informe()
        self.assertFalse(self.w.partes['diario'].get_active() or self.w.partes['componentes'].get_active())
        self.foto('elegir')
        self.w.partes['cierres'].set_active(False)
        self.fila('Ver informe').emit('activated')
        self.assertTrue(hasta(lambda: hasattr(self.w, 'texto')))
        self.assertEqual(self.w._contenido(), 'partes: equipo servicios')
        self.foto('informe')
        ancho = self.w.nav.get_visible_page().measure(Gtk.Orientation.HORIZONTAL, -1).minimum
        self.assertLessEqual(ancho, 360)
        self.w.texto.get_buffer().set_text('lo que yo dejé')
        with tempfile.TemporaryDirectory() as d:
            self.w.escribir(Gio.File.new_for_path(f'{d}/a.md'))
            with open(f'{d}/a.md') as f:
                self.assertEqual(f.read(), 'lo que yo dejé')
            self.assertEqual(os.stat(f'{d}/a.md').st_mode & 0o077, 0)
            self.w.escribir(Gio.File.new_for_path(f'{d}/no/existe.md'))     # avisa, no se cae

    def test_si_falla_lo_dice(self):
        with mock.patch.object(datos, 'equipo', side_effect=RuntimeError('a < b')):
            w = v.Ventana(self.app)
            self.addCleanup(w.destroy)
            self.assertTrue(hasta(lambda: w.hueco.get_child().get_title() == 'No se pudo revisar'))
        self.assertTrue(w.otra_vez.get_sensitive())
