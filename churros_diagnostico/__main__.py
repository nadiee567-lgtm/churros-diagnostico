import argparse
import sys


def main():
    p = argparse.ArgumentParser(prog='churros-diagnostico', description='Sin opciones abre la ventana.')
    orden = p.add_subparsers(dest='orden')
    orden.add_parser('problemas', help='qué anda mal')
    orden.add_parser('cierres', help='programas que se cerraron solos')
    orden.add_parser('actividad', help='qué programas usan más memoria y procesador')
    orden.add_parser('componentes', help='BIOS, batería, temperaturas, USB y piezas')
    i = orden.add_parser('informe', help='escribe el informe para pedir ayuda, sin mandarlo')
    i.add_argument('--componentes', action='store_true', help='agrega BIOS, batería, USB y piezas')
    i.add_argument('--diario', action='store_true', help='agrega los errores del sistema')
    a = p.parse_args()
    if not a.orden:
        from .ventana import principal
        return principal()

    from . import actividad, componentes, datos, informe, problemas
    try:
        if a.orden == 'informe':
            partes = {k for k, (_t, _e, marcada) in informe.PARTES.items() if marcada}
            print(informe.crear(partes | {k for k in ('componentes', 'diario') if getattr(a, k)}), end='')
            print('Léelo antes de compartirlo: puede quedar algo personal.', file=sys.stderr)
        elif a.orden == 'cierres':
            for c in datos.cierres():
                print(f'{informe.fecha(c.fechas[0])}  {datos.veces(len(c.fechas)):>9}  {c.programa}: {datos.causa(c)}')
            if not datos.se_registran_cierres():
                print('Los cierres no se registran: falta instalar systemd-coredump.', file=sys.stderr)
        elif a.orden == 'componentes':
            for titulo, filas in componentes.todo():
                print(titulo, *(f'  {k}: {v}' if v else f'  {k}' for k, v in filas), sep='\n')
        elif a.orden == 'actividad':
            memoria, procesador = actividad.medir()
            print('Memoria', *(f'  {datos.tamano(v):>8}  {k}' for k, v in memoria), sep='\n')
            print('Procesador', *(f'  {v:>6.0f} %  {k}' for k, v in procesador), sep='\n')
        else:
            encontrados, no_revisado = problemas.revisar()
            for x in encontrados:
                print(f'{"GRAVE" if x.grave else "aviso"}  {x.titulo}\n       {x.consejo}')
            for nombre, motivo in no_revisado:
                print(f'?      No se pudo revisar: {nombre}. {motivo}')
            if not encontrados:
                print('No encontré problemas' + (' en lo que pude revisar.' if no_revisado else '.'))
            return 1 if encontrados else 0
    except datos.NoSePudo as e:
        print(e, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
