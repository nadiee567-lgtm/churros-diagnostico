"""Errores que encontró un revisor externo el 31-dic-2026. Cada prueba fallaba antes del arreglo."""
import unittest
from unittest import mock

from churros_diagnostico import actividad, apagones, cambios, comparar, componentes, datos, informe, problemas, tapar, ventana
from churros_diagnostico.datos import NoSePudo


class Revision(unittest.TestCase):
    def test_el_resumen_dice_si_falto_revisar(self):
        for no_revisado, dice in (([('Salud del disco', 'Falta busctl')], True), ([], False)):
            with mock.patch.object(informe.problemas, 'revisar', return_value=([], no_revisado)):
                self.assertEqual('En lo que pude revisar.' in informe.resumen(), dice)

    def test_galletas_y_nombre_de_la_red(self):
        for texto in ('Cookie: tema=oscuro; PHPSESSID=Casa de Ana', 'Set-Cookie: a="1"; id=Casa de Ana; Path=/',
                      "Config: added 'ssid' value 'Casa de Ana'", '{"ssid": "Casa de Ana"}',
                      "(wlan0): Activation: starting connection 'Casa de Ana' (uuid)",
                      "Activation: (wifi) access point 'Casa de Ana' has security",
                      'Connected to wireless network "Casa de Ana"',
                      'audit: op="connection-activate" uuid="x" name="Casa de Ana" pid=1',
                      "policy: set 'Casa de Ana' (wlan0) as default for IPv4 routing and DNS"):
            with self.subTest(texto):
                self.assertNotIn('Casa', tapar.tapar(texto, []))

    def test_paquete_sin_arquitectura(self):
        # «Qué cambió antes» compara este nombre con los de cambios.py, que no la llevan.
        with mock.patch.object(datos.shutil, 'which', return_value='/x'), \
                mock.patch.object(datos, 'correr', return_value='libgtk-4-1:amd64: /usr/lib/x.so\n'):
            self.assertEqual(datos.paquete('/usr/lib/x.so'), 'libgtk-4-1')

    def test_nombre_del_programa(self):
        for exe, comando, nombre in (
                ('node-22', 'node\0/opt/app/servidor.js', 'servidor.js'), ('bash', 'bash\0-lc\0curl x/abc123', 'bash'),
                ('perl', 'perl\0-ne\0print/abc123', 'perl'), ('python3.13', 'python3\0-Ic\0x/abc123', 'python3.13'),
                ('python3.13', 'python3\0-E\0/x/app.py', 'app.py'), ('node-22', 'node\0--eval=1\0x/abc123', 'node-22')):
            with self.subTest(comando), mock.patch.object(actividad.os, 'readlink', return_value=f'/usr/bin/{exe}'), \
                    mock.patch.object(actividad, 'leer', return_value=comando):
                self.assertEqual(actividad._nombre('7', 'x'), nombre)

    def test_programa_con_parentesis(self):
        texto = 'Out of memory: Killed process 71 (Web (x) Co) total-vm:1kB, UID:1000'
        with mock.patch.object(problemas, 'pedir_diario'), mock.patch.object(problemas, 'correr', return_value=texto):
            self.assertIn('Web (x) Co', problemas.memoria_agotada()[0].consejo)

    def test_calor(self):
        h = '/sys/class/hwmon/hwmon3'
        lecturas = {f'{h}/name': 'nvme', f'{h}/temp1_input': '84850', f'{h}/temp1_crit': '84850', f'{h}/temp2_input': '90850'}
        with mock.patch.object(componentes.glob, 'glob', lambda p: [h] if p.endswith('hwmon*') else [
                f'{h}/temp1_input', f'{h}/temp2_input']), \
                mock.patch.object(componentes, 'leer', lambda r: lecturas.get(r, '')):
            self.assertEqual(len(problemas.temperatura()), 1)       # el otro sensor marca más, pero no dice su límite
        for limite, avisos in ((60, 1), (10, 0), (0, 0)):
            t = componentes.Temperatura('Disco', 65, limite)
            with self.subTest(limite), mock.patch.object(componentes, 'temperaturas', return_value=[t]):
                self.assertEqual(len(problemas.temperatura()), avisos)

    def test_mensajes_normales_no_son_pistas(self):
        for mensaje, palabra in (
                ('ACPI Debug: "x"', 'pista'), ('nvme nvme0: Shutdown timeout set to 10 seconds', 'pista'),
                ('BUG: kernel NULL pointer dereference', 'sistema'), ('nvme nvme0: I/O 12 QID 3 timeout, aborting', 'disco')):
            with self.subTest(mensaje):
                self.assertIn(palabra, apagones.explicar([(1, 'kernel', mensaje)])[0])

    def test_paquete_retenido_sigue_instalado(self):
        with mock.patch.object(comparar.shutil, 'which', return_value='/x'), \
                mock.patch.object(comparar, 'correr', return_value='ii  vlc 1\nhi  mesa 2\nrc  viejo 3\n'):
            self.assertEqual(comparar._paquetes(), {'vlc': '1', 'mesa': '2'})

    def test_piezas_iguales_y_su_nombre(self):
        disco = componentes.Pieza('Samsung NVMe', 'Disco', 'nvme', '144d:a80a', True)
        dos, una = comparar._piezas(lambda: [disco, disco]), comparar._piezas(lambda: [disco])
        sin = comparar._piezas(lambda: [disco._replace(controlador='')])
        self.assertEqual(una, {'144d:a80a': 'Samsung NVMe (nvme)'})
        for antes, ahora in ((dos, una), (una, sin)):
            (_titulo, filas), = comparar.diferencias({'dentro': antes}, {'dentro': ahora})
            self.assertIn('Samsung NVMe', filas[0][0])

    def test_se_tapa_antes_de_cortar(self):
        visible = 'https://juan:supersecreta'
        linea = 'z' * (299 - len(visible)) + f' {visible}@example.com/repo'
        with mock.patch.object(datos, 'pedir_diario'), mock.patch.object(informe, 'correr', return_value=linea):
            texto = informe.crear({'diario'})
        self.assertIn('zzz', texto)
        self.assertNotIn('supersecreta', texto)

    def test_el_paquete_sale_aunque_falte_el_registro(self):
        filas = {}

        def fila(titulo, sub='', *_):
            filas[titulo] = f = mock.MagicMock(sub=sub)
            f.set_subtitle.side_effect = lambda s: setattr(f, 'sub', s)
            return f
        with mock.patch.multiple(ventana, Adw=mock.DEFAULT, Gtk=mock.DEFAULT, Pango=mock.DEFAULT, boton=mock.DEFAULT,
                                 pagina=mock.DEFAULT, fila=fila, en_hilo=lambda f, listo: listo(f(), None)) as v, \
                mock.patch.object(datos, 'paquete', return_value='vlc-bin'), \
                mock.patch.object(cambios, 'antes_de', side_effect=NoSePudo('sin registro')):
            ventana.Ventana.abrir_cierre(mock.MagicMock(), datos.Cierre('vlc', '/usr/bin/vlc', '', [1.8e9], 'm'))
        self.assertEqual(filas['Paquete'].sub, 'vlc-bin')
        v['Adw'].ExpanderRow.return_value.set_subtitle.assert_called_with('sin registro')      # no «Nada»
