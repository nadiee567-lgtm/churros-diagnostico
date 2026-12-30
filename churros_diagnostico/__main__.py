import argparse
import sys

from .idioma import _


def main():
    p = argparse.ArgumentParser(prog='churros-diagnostico', description=_('Sin opciones abre la ventana.'))
    orden = p.add_subparsers(dest='orden')
    def comando(nombre, ingles, ayuda):
        c = orden.add_parser(nombre, aliases=[ingles], help=ayuda)
        c.set_defaults(orden=nombre)
        return c
    comando('problemas', 'problems', _('qué anda mal'))
    comando('cierres', 'crashes', _('programas que se cerraron solos'))
    comando('actividad', 'activity', _('qué programas usan más memoria y procesador'))
    comando('componentes', 'hardware', _('BIOS, batería, temperaturas, USB y piezas'))
    i = comando('informe', 'report', _('escribe el informe para pedir ayuda, sin mandarlo'))
    i.add_argument('--componentes', '--hardware', action='store_true', help=_('agrega BIOS, batería, USB y piezas'))
    i.add_argument('--diario', '--log', action='store_true', help=_('agrega los errores del sistema'))
    a = p.parse_args()
    if not a.orden:
        from .ventana import principal
        return principal()

    from . import actividad, componentes, datos, informe, problemas
    try:
        if a.orden == 'informe':
            partes = {k for k, (_t, _e, marcada) in informe.PARTES.items() if marcada}
            print(informe.crear(partes | {k for k in ('componentes', 'diario') if getattr(a, k)}), end='')
            print(_('Léelo antes de compartirlo: puede quedar algo personal.'), file=sys.stderr)
        elif a.orden == 'cierres':
            for c in datos.cierres():
                print(f'{informe.fecha(c.fechas[0])}  {datos.veces(len(c.fechas)):>9}  {c.programa}: {datos.causa(c)}')
            if not datos.se_registran_cierres():
                print(_('Los cierres no se registran: falta instalar systemd-coredump.'), file=sys.stderr)
        elif a.orden == 'componentes':
            for titulo, filas in componentes.todo():
                print(titulo, *(f'  {k}: {v}' if v else f'  {k}' for k, v in filas), sep='\n')
        elif a.orden == 'actividad':
            memoria, procesador = actividad.medir()
            print(_('Memoria'), *(f'  {datos.tamano(v):>8}  {k}' for k, v in memoria), sep='\n')
            print(_('Procesador'), *(f'  {v:>6.0f} %  {k}' for k, v in procesador), sep='\n')
        else:
            encontrados, no_revisado = problemas.revisar()
            for x in encontrados:
                print(f'{_("GRAVE") if x.grave else _("aviso")}  {x.titulo}\n       {x.consejo}')
            for nombre, motivo in no_revisado:
                print('?     ', _('No se pudo revisar: {nombre}. {motivo}').format(nombre=nombre, motivo=motivo))
            if not encontrados:
                print(_('No encontré problemas'), _('En lo que pude revisar.') if no_revisado else '', sep='. ')
            return 1 if encontrados else 0
    except datos.NoSePudo as e:
        print(e, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
