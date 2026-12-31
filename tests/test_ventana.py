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

from churros_diagnostico import VERSION, apagones, cambios, comparar, datos, historial, informe, problemas, qr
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
        p = mock.patch.object(cambios, 'antes_de', return_value=[cambios.Cambio(1.8e9, 'actualizado', 'mesa', '26')])
        p.start()
        self.addCleanup(p.stop)
        self.fila('showtime').emit('activated')
        self.assertTrue(hasta(lambda: self.w.nav.get_visible_page().get_title() == 'showtime'))
        self.foto('cierre')
        self.assertIn(datos.causa(CIERRE), self.textos())
        self.assertTrue(any('y 2 veces más' in t for t in self.textos()))
        self.assertTrue(hasta(lambda: 'Buscando…' not in self.textos()))
        self.assertIn('mesa 26 (actualizado)', self.textos())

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

    def ir(self, titulo, espera):
        self.fila(titulo).emit('activated')
        self.assertTrue(hasta(lambda: espera in self.textos()), (titulo, espera, self.textos()))
        ancho = self.w.nav.get_visible_page().measure(Gtk.Orientation.HORIZONTAL, -1).minimum
        self.assertLessEqual(ancho, 360)

    def volver(self):
        self.w.nav.pop()
        self.assertTrue(hasta(lambda: 'Componentes' in self.textos()))

    def test_cambios_apagones_e_historial(self):
        cosas = [cambios.Cambio(1.8e9, 'actualizado', f'p{i}', '1') for i in range(70)]
        self.abrir()
        with mock.patch.object(cambios, 'por_dia', return_value=(
                [cambios.Dia('2026-12-24', ['La PC se apagó de golpe'], cosas),
                 cambios.Dia('2026-12-20', ['vlc se cerró 2 veces'], [])], ['sin permiso'])):
            self.ir('Qué cambió', '2026-12-24')
        self.foto('cambios')
        self.assertIn('La PC se apagó de golpe\n70 paquetes cambiaron', self.textos())
        self.assertIn('y 10 más', self.textos())
        self.assertIn('sin permiso', self.textos())
        self.volver()
        with mock.patch.object(apagones, 'todos', return_value=[
                apagones.Apagon(1.8e9, 'Estaba <suspendida>', 'Apágala', ['19:21 kernel: PM: suspend entry'])]):
            self.ir('Apagones de golpe', 'Estaba <suspendida>')
        self.foto('apagones')
        self.volver()
        with mock.patch.object(historial, 'series', return_value=([
                historial.Serie('Batería', 'Conserva 88 %', [95, 93, 90, 88]), historial.Serie('Nada', 'x', []),
                historial.Serie('Ceros', 'y', [0, 0])], 1.8e9)):
            self.ir('Cómo ha ido', 'Conserva 88 %')
        self.foto('historial')
        self.assertEqual(len(dentro(self.w.nav.get_visible_page(), v.Barras)), 2)

    def test_comparar(self):
        self.abrir()
        guardados = []
        with mock.patch.object(comparar, 'comparar', return_value=None), \
                mock.patch.object(comparar, 'guardar', lambda: guardados.append(1)):
            self.ir('Comparar con cuando iba bien', 'Guardar cómo está hoy')
            self.fila('Guardar cómo está hoy').emit('activated')
            self.assertTrue(hasta(lambda: guardados and 'Guardar cómo está hoy' in self.textos()))
        self.volver()
        with mock.patch.object(comparar, 'comparar', return_value=(1.8e9, [('Piezas', [('Ratón', 'Ya no está')])])), \
                mock.patch.object(comparar, 'guardar', lambda: guardados.append(2)):
            self.ir('Comparar con cuando iba bien', 'Ratón')
            self.foto('comparar')
            self.fila('Guardar cómo está hoy').emit('activated')
            self.assertTrue(hasta(self.w.get_visible_dialog))
            self.foto('reemplazar')
            self.assertEqual(guardados, [1])        # sin confirmar no se reemplaza
            d = self.w.get_visible_dialog()
            d.emit('response', 'no')
            self.assertEqual(guardados, [1])
            d.emit('response', 'si')
            self.assertTrue(hasta(lambda: guardados == [1, 2]))
            d.force_close()

    def test_qr_sigue_al_texto(self):
        try:
            qr._biblioteca()
        except datos.NoSePudo as e:
            self.skipTest(str(e))
        self.abrir()
        with mock.patch.object(informe, 'resumen', return_value='Sistema: ChurrOS ñ\n- Falta reiniciar'):
            self.w.abrir_informe()
            self.fila('Resumen en código QR').emit('activated')
            self.assertTrue(hasta(lambda: hasattr(self.w, 'texto_qr')))
        self.foto('qr')
        primero = self.w.dibujo_qr.matriz
        self.assertEqual(primero, qr.matriz('Sistema: ChurrOS ñ\n- Falta reiniciar'))
        self.w.texto_qr.get_buffer().set_text('otra cosa')
        self.assertEqual(self.w.dibujo_qr.matriz, qr.matriz('otra cosa'))
        self.w.texto_qr.get_buffer().set_text('x' * 9999)
        self.assertEqual(self.w.dibujo_qr.matriz, [])

    def test_informe_se_elige_se_edita_y_se_guarda(self):
        self.abrir()
        self.w.abrir_informe()
        self.assertFalse(self.w.partes['diario'].get_active() or self.w.partes['componentes'].get_active())
        self.foto('elegir')
        self.w.partes['cierres'].set_active(False)
        self.fila('Ver informe').emit('activated')
        self.assertTrue(hasta(lambda: hasattr(self.w, 'texto')))
        self.assertEqual(self.w._contenido(), 'partes: apagones equipo servicios')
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

    def test_acerca_de(self):
        self.abrir()
        self.w.b_acerca.emit('clicked')
        self.assertTrue(hasta(self.w.get_visible_dialog))
        d = self.w.get_visible_dialog()
        self.assertEqual((d.get_license_type(), d.get_website(), d.get_version()),
                         (Gtk.License.GPL_3_0_ONLY, 'https://churroslinux.org', VERSION))
        self.foto('acerca')
