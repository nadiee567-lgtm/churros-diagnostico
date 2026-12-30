import os
import tempfile

os.environ['LANGUAGE'] = 'es'      # las pruebas comparan textos en español, sea cual sea el idioma de la PC
_estado = tempfile.TemporaryDirectory()
os.environ['XDG_STATE_HOME'] = _estado.name        # para no tocar el historial de quien las corre
