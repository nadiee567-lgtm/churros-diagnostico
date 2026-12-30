import ast
import gettext
import re
import unittest
from pathlib import Path

from churros_diagnostico import idioma

CODIGO = Path(idioma.__file__).parent


def textos():
    """Lo que el código manda traducir."""
    for archivo in CODIGO.glob('*.py'):
        for n in ast.walk(ast.parse(archivo.read_text())):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('_', 'ngettext'):
                yield n.args[0].value


class Idioma(unittest.TestCase):
    def test_elegir(self):
        for entorno, espera in (
                ({'LANG': 'es_MX.UTF-8'}, 'es'), ({'LANG': 'en_US.UTF-8'}, 'en'), ({'LANG': 'fr_FR.UTF-8'}, 'en'),
                ({}, 'es'), ({'LANG': 'C.UTF-8'}, 'es'), ({'LANGUAGE': 'fr:es', 'LANG': 'en_US.UTF-8'}, 'es'),
                ({'LC_ALL': 'en_GB', 'LANG': 'es_MX'}, 'en'), ({'LANGUAGE': '', 'LANG': 'es'}, 'es')):
            with self.subTest(entorno):
                self.assertEqual(idioma.elegir(entorno), espera)

    def test_el_ingles_esta_completo(self):
        """Si falla: agrega el texto a po/en.po y corre ./traducir.sh"""
        en = gettext.translation('churros-diagnostico', CODIGO / 'locale', ['en'])
        self.assertEqual((en.ngettext('una vez', '{n} veces', 1), en.ngettext('una vez', '{n} veces', 3)),
                         ('once', '{n} times'))
        hay = {k[0] if isinstance(k, tuple) else k for k in en._catalog}
        todos = set(textos())
        self.assertGreater(len(todos), 150)
        for t in todos:
            with self.subTest(t):
                self.assertIn(t, hay)
                if t != 'una vez':
                    huecos = [sorted(re.findall(r'{(\w+)', x)) for x in (t, en.gettext(t))]
                    self.assertEqual(*huecos)
