"""Lo único que la app escribe por su cuenta: su historial y la foto de «cuando iba bien», en su propia carpeta."""
import json
import os
import tempfile
from pathlib import Path

from .datos import NoSePudo
from .idioma import _


def carpeta():
    return Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'churros-diagnostico'


def leer(nombre):
    """None si no existe. Si está dañado lo dice, para no escribirle encima."""
    archivo = carpeta() / nombre
    try:
        return json.loads(archivo.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise NoSePudo(_('No se pudo leer {archivo}.').format(archivo=archivo)) from None


def escribir(nombre, dato):
    """Primero en un archivo aparte: si se va la luz a la mitad, queda el anterior completo."""
    try:
        carpeta().mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, nuevo = tempfile.mkstemp(dir=carpeta(), prefix=nombre)      # solo lo puede leer su dueño
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(dato, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(nuevo, carpeta() / nombre)
        except BaseException:
            os.unlink(nuevo)
            raise
    except OSError as e:
        raise NoSePudo(_('No se pudo guardar en {carpeta}: {error}').format(
            carpeta=carpeta(), error=e.strerror)) from None
