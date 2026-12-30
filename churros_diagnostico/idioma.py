"""Los textos están en español en el código; las traducciones, en po/. Quien no usa español los ve en inglés."""
import gettext
import os
from pathlib import Path

IDIOMAS = {'es', 'en'}


def elegir(entorno=os.environ):
    pedidos = next((entorno[v] for v in ('LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG') if entorno.get(v)), 'C')
    for x in pedidos.split(':'):
        codigo = x.split('.')[0].split('_')[0].lower()
        if codigo in IDIOMAS:
            return codigo
        if codigo in ('c', 'posix'):
            return 'es'         # sin idioma elegido: el del código
    return 'en'


_t = gettext.translation('churros-diagnostico', Path(__file__).parent / 'locale', [elegir()], fallback=True)
_, ngettext = _t.gettext, _t.ngettext
