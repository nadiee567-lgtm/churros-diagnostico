"""La ventana. Solo usa GTK 4.18 y libadwaita 1.7 (Debian 13), sin nada propio de un
compositor: por eso sirve igual en Niri, KDE Plasma y Xfce, en Wayland o en Xorg."""
import platform
import threading

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk, Pango  # noqa: E402

from . import (  # noqa: E402
    APP_ID, VERSION, actividad, apagones, cambios, comparar, componentes, datos, historial, informe, problemas, qr)
from .idioma import _  # noqa: E402

CSS = ':root { --accent-bg-color: #EA580C; }'


def en_hilo(f, cb):
    """Corre f() sin congelar la ventana y luego llama cb(valor, error)."""
    def trabajo():
        try:
            r = (f(), None)
        except Exception as e:      # se enseña; que nunca se quede cargando para siempre
            r = (None, e)
        GLib.idle_add(lambda: cb(*r) and False)
    threading.Thread(target=trabajo, daemon=True).start()


def fila(titulo, sub='', icono=None):
    f = Adw.ActionRow(title=titulo, subtitle=sub, use_markup=False, subtitle_selectable=bool(sub))
    if icono:
        f.add_prefix(Gtk.Image(icon_name=icono, accessible_role=Gtk.AccessibleRole.PRESENTATION))
    return f


def boton(titulo, f):
    b = Adw.ButtonRow(title=titulo)
    b.connect('activated', lambda _b: f())
    return b


def pagina(titulo, contenido):
    vista = Adw.ToolbarView(content=contenido)
    vista.add_top_bar(Adw.HeaderBar())
    return Adw.NavigationPage(title=titulo, child=vista)


def con_flecha(titulo, sub, f):
    r = fila(titulo, sub)
    r.set_subtitle_selectable(False)
    r.set_activatable(True)
    r.add_suffix(Gtk.Image(icon_name='go-next-symbolic', accessible_role=Gtk.AccessibleRole.PRESENTATION))
    r.connect('activated', lambda _r: f())
    return r


def cargando(texto):
    return Adw.StatusPage(title=texto, paintable=Adw.SpinnerPaintable())


def lista_plegada(titulo, sub, textos):
    e = Adw.ExpanderRow(title=titulo, subtitle=sub, use_markup=False)
    for t in textos:
        e.add_row(fila(t))
    return e


def _rectangulo(s, color, x, y, ancho, alto):
    s.append_color(color, Graphene.Rect().init(x, y, ancho, alto))


class Barras(Gtk.Widget):
    """Una barra por dato, desde cero, para ver de un vistazo si sube o baja."""
    def __init__(self, valores):
        super().__init__(height_request=48, hexpand=True, accessible_role=Gtk.AccessibleRole.PRESENTATION,
                         margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.valores = valores[-40:]

    def do_snapshot(self, s):
        paso, alto, tope = min(24, self.get_width() / len(self.valores)), self.get_height(), max(self.valores) or 1
        for i, v in enumerate(self.valores):
            h = max(1, alto * v / tope)
            _rectangulo(s, self.get_color(), i * paso, alto - h, paso * 0.7, h)


class CuadroQR(Gtk.Widget):
    def __init__(self):
        super().__init__(height_request=300, width_request=300, vexpand=True, accessible_role=Gtk.AccessibleRole.IMG)
        self.update_property([Gtk.AccessibleProperty.LABEL], [_('Código QR con el texto de abajo')])
        self.matriz = []

    def do_snapshot(self, s):
        if not self.matriz:
            return
        negro, blanco = Gdk.RGBA(0, 0, 0, 1), Gdk.RGBA(1, 1, 1, 1)      # con el tema oscuro no lo leería un celular
        n = len(self.matriz)
        lado = min(self.get_width(), self.get_height()) / n      # sin redondear: más grande se lee mejor
        x0, y0 = (self.get_width() - n * lado) / 2, (self.get_height() - n * lado) / 2
        _rectangulo(s, blanco, x0, y0, n * lado, n * lado)
        for y, f in enumerate(self.matriz):
            for x, lleno in enumerate(f):
                if lleno:
                    _rectangulo(s, negro, x0 + x * lado, y0 + y * lado, lado, lado)


def acerca(ventana):
    d = Adw.AboutDialog(
        application_name=_('Diagnóstico'), application_icon='utilities-system-monitor-symbolic', version=VERSION,
        developer_name='nadiee567', website='https://churroslinux.org', copyright='© 2026 nadiee567',
        license_type=Gtk.License.GPL_3_0_ONLY,
        comments=_('Hecho para ChurrOS. Puedes usarlo, compartirlo y cambiarlo, pero conserva los créditos y la licencia GPL 3.'))
    d.add_link(_('Código fuente'), 'https://github.com/nadiee567-lgtm/churros-diagnostico')
    d.present(ventana)


class Ventana(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=_('Diagnóstico'), default_width=640, default_height=720,
                         width_request=360, height_request=300)
        self.hueco = Adw.Bin(vexpand=True)
        cabeza = Adw.HeaderBar()
        self.otra_vez = Gtk.Button(icon_name='view-refresh-symbolic', tooltip_text=_('Revisar otra vez'))
        self.otra_vez.connect('clicked', lambda _b: self.revisar())
        cabeza.pack_start(self.otra_vez)
        self.b_acerca = Gtk.Button(icon_name='dialog-information-symbolic', tooltip_text=_('Acerca de'))
        self.b_acerca.connect('clicked', lambda _b: acerca(self))
        cabeza.pack_start(self.b_acerca)
        b = Gtk.Button(label=_('Crear informe'), css_classes=['suggested-action'])
        b.connect('clicked', lambda _b: self.abrir_informe())
        cabeza.pack_end(b)
        vista = Adw.ToolbarView(content=self.hueco)
        vista.add_top_bar(cabeza)
        self.nav = Adw.NavigationView()
        self.nav.add(Adw.NavigationPage(title=_('Diagnóstico'), child=vista))
        self.avisos = Adw.ToastOverlay(child=self.nav)
        self.set_content(self.avisos)
        self.revisar()

    def decir(self, texto):
        self.avisos.add_toast(Adw.Toast(title=texto, use_markup=False))

    # ── Principal ────────────────────────────────────────────────────────
    def revisar(self):
        self.otra_vez.set_sensitive(False)
        self.hueco.set_child(cargando(_('Revisando tu PC…')))

        def todo():
            try:
                cierres = datos.cierres()
            except datos.NoSePudo as e:
                cierres = e
            return problemas.revisar(), cierres, datos.sistema() + datos.equipo()
        en_hilo(todo, self._pintar)

    def _pintar(self, valor, error):
        self.otra_vez.set_sensitive(True)
        if error:
            self.hueco.set_child(Adw.StatusPage(icon_name='dialog-error-symbolic', title=_('No se pudo revisar'),
                                                description=GLib.markup_escape_text(str(error))))
            return
        (encontrados, no_revisado), cierres, pc = valor
        p = Adw.PreferencesPage()

        g = Adw.PreferencesGroup(title=_('Necesita atención') if encontrados else '')
        for x in encontrados:
            g.add(fila(x.titulo, x.consejo, 'dialog-error-symbolic' if x.grave else 'dialog-warning-symbolic'))
        if not encontrados:
            g.add(fila(_('No encontré problemas'), _('En lo que pude revisar.') if no_revisado else '',
                       'emblem-ok-symbolic'))
        if no_revisado:
            e = Adw.ExpanderRow(title=_('No se pudo revisar todo ({n})').format(n=len(no_revisado)))
            for nombre, motivo in no_revisado:
                e.add_row(fila(nombre, motivo))
            g.add(e)
        p.add(g)

        g = Adw.PreferencesGroup(title=_('Programas que se cerraron solos'), description=_('En los últimos 30 días'))
        if isinstance(cierres, datos.NoSePudo):
            g.add(fila(_('No se pudo leer'), str(cierres)))
        else:
            if not datos.se_registran_cierres():
                g.add(fila(_('Tu PC no está guardando los cierres'),
                           _('Para guardar los siguientes, instala el paquete systemd-coredump.'),
                           'dialog-information-symbolic'))
            elif not cierres:
                g.add(fila(_('Ninguno')))
            for c in cierres:
                g.add(con_flecha(
                    c.programa, informe.cuantas(c), lambda c=c: self.abrir_cierre(c)))
        p.add(g)

        g = Adw.PreferencesGroup(title=_('Mira más'))
        g.add(con_flecha(_('Qué usa más tu PC'), _('Los programas que gastan más memoria y procesador'),
                         self.abrir_actividad))
        g.add(con_flecha(_('Qué cambió'), _('Lo que se instaló y lo que empezó a fallar, día por día'),
                         self.abrir_cambios))
        g.add(con_flecha(_('Apagones de golpe'), _('Qué pasaba justo antes'), self.abrir_apagones))
        g.add(con_flecha(_('Cómo ha ido'), _('Batería, disco y arranque con el tiempo'), self.abrir_historial))
        g.add(con_flecha(_('Comparar con cuando iba bien'), _('Qué es distinto ahora'), self.abrir_comparar))
        g.add(con_flecha(_('Componentes'), _('BIOS, batería, temperaturas, USB y piezas'), self.abrir_componentes))
        p.add(g)

        g = Adw.PreferencesGroup(title=_('Tu PC'))
        for nombre, dato in pc:
            f = fila(nombre, dato)
            f.add_css_class('property')
            g.add(f)
        p.add(g)
        self.hueco.set_child(p)

    # ── Páginas que tardan en leerse ─────────────────────────────────────
    def _abrir_leyendo(self, titulo, leer, pintar):
        hueco = Adw.Bin()
        self.nav.push(pagina(titulo, hueco))

        def otra_vez():
            hueco.set_child(cargando(_('Leyendo…')))
            en_hilo(leer, listo)

        def listo(valor, error):
            hueco.set_child(Adw.StatusPage(
                icon_name='dialog-error-symbolic', title=_('No se pudo leer'),
                description=GLib.markup_escape_text(str(error))) if error else pintar(valor, otra_vez))
        otra_vez()

    def abrir_actividad(self):
        def pintar(valor, otra_vez):
            p = Adw.PreferencesPage()
            for titulo, sub, filas, medida in (
                    (_('Memoria'), '', valor[0], datos.tamano),
                    (_('Procesador'), _('100 % es el procesador completo'), valor[1],
                     lambda n: _('{n:.0f} %').format(n=n))):
                g = Adw.PreferencesGroup(title=titulo, description=sub)
                for nombre, n in filas:
                    f = fila(nombre)
                    f.add_suffix(Gtk.Label(label=medida(n), css_classes=['numeric', 'dim-label']))
                    g.add(f)
                if not filas:
                    g.add(fila(_('Está tranquilo')))
                p.add(g)
            g = Adw.PreferencesGroup()
            g.add(boton(_('Medir otra vez'), otra_vez))
            p.add(g)
            return p
        self._abrir_leyendo(_('Qué usa más tu PC'), actividad.medir, pintar)

    def abrir_componentes(self):
        def pintar(valor, _otra_vez):
            p = Adw.PreferencesPage()
            for titulo, filas in valor:
                g = Adw.PreferencesGroup(title=titulo)
                for nombre, dato in filas:
                    g.add(fila(nombre, dato))
                p.add(g)
            return p
        self._abrir_leyendo(_('Componentes'), componentes.todo, pintar)

    def abrir_cambios(self):
        def pintar(valor, _otra_vez):
            dias, faltan = valor
            p = Adw.PreferencesPage()
            g = Adw.PreferencesGroup(description=_('Si algo empezó a fallar, mira qué se instaló ese día o poco antes. '
                                                   'No siempre es la causa.'))
            for d in dias:
                partes = d.hechos + ([cambios.cuantos(d.cambios)] if d.cambios else [])
                g.add(lista_plegada(d.fecha, '\n'.join(partes), informe.resumen_de(d.cambios, 60))
                      if d.cambios else fila(d.fecha, '\n'.join(partes)))
            if not dias:
                g.add(fila(_('Nada en los últimos 30 días')))
            for x in faltan:
                g.add(fila(_('No se pudo leer'), x))
            p.add(g)
            return p
        self._abrir_leyendo(_('Qué cambió'), cambios.por_dia, pintar)

    def abrir_apagones(self):
        def pintar(valor, _otra_vez):
            p = Adw.PreferencesPage()
            for a in valor:
                g = Adw.PreferencesGroup(title=informe.fecha(a.fecha))
                g.add(fila(a.motivo, a.consejo))
                g.add(lista_plegada(_('Lo último que se anotó'), '', a.lineas))
                p.add(g)
            if not valor:
                g = Adw.PreferencesGroup()
                g.add(fila(_('Ninguno en los últimos 30 días'), '', 'emblem-ok-symbolic'))
                p.add(g)
            return p
        self._abrir_leyendo(_('Apagones de golpe'), apagones.todos, pintar)

    def abrir_historial(self):
        def pintar(valor, _otra_vez):
            series, desde = valor
            p = Adw.PreferencesPage()
            for s in series:
                g = Adw.PreferencesGroup(title=s.titulo)
                g.add(fila(s.resumen))
                if len(s.valores) > 1:
                    g.add(Adw.PreferencesRow(child=Barras(s.valores), activatable=False, focusable=False))
                p.add(g)
            p.add(Adw.PreferencesGroup(description=_(
                'La batería y el disco se anotan una vez al día, cuando abres Diagnóstico. Desde el {fecha}.').format(
                    fecha=informe.fecha(desde)[:10])))
            return p
        self._abrir_leyendo(_('Cómo ha ido'), historial.series, pintar)

    def abrir_comparar(self):
        def pintar(valor, otra_vez):
            p = Adw.PreferencesPage()

            def guardar():
                def listo(_valor, error):
                    self.decir(str(error) if error else _('Guardado. Cuando algo falle, compara.'))
                    otra_vez()
                en_hilo(comparar.guardar, listo)

            def preguntar():
                d = Adw.AlertDialog(heading=_('¿Reemplazar lo guardado?'), body=_(
                    'Se pierde lo que guardaste el {fecha}. Hazlo solo si ahora la PC va bien.').format(
                        fecha=informe.fecha(valor[0])))
                d.add_response('no', _('Cancelar'))
                d.add_response('si', _('Reemplazar'))
                d.set_response_appearance('si', Adw.ResponseAppearance.DESTRUCTIVE)
                d.set_close_response('no')
                d.connect('response', lambda _d, r: r == 'si' and guardar())
                d.present(self)
            if not valor:
                g = Adw.PreferencesGroup(description=_(
                    'Guarda cómo está tu PC hoy, si va bien. El día que falle, aquí verás qué es distinto: programas, '
                    'servicios y piezas. Se queda en tu PC.'))
                g.add(boton(_('Guardar cómo está hoy'), guardar))
                p.add(g)
                return p
            fecha, distinto = valor
            g = Adw.PreferencesGroup(description=_('Comparado con el {fecha}').format(fecha=informe.fecha(fecha)))
            for titulo, filas in distinto:
                e = Adw.ExpanderRow(title=titulo, subtitle=str(len(filas)), use_markup=False)
                for nombre, que in filas[:60]:
                    e.add_row(fila(nombre, que))
                if len(filas) > 60:
                    e.add_row(fila(_('y {n} más').format(n=len(filas) - 60)))
                g.add(e)
            if not distinto:
                g.add(fila(_('Todo sigue igual.'), '', 'emblem-ok-symbolic'))
            p.add(g)
            g = Adw.PreferencesGroup()
            g.add(boton(_('Guardar cómo está hoy'), preguntar))
            p.add(g)
            return p
        self._abrir_leyendo(_('Comparar con cuando iba bien'), comparar.comparar, pintar)

    # ── Un cierre ────────────────────────────────────────────────────────
    def abrir_cierre(self, c):
        p = Adw.PreferencesPage()
        g = Adw.PreferencesGroup(title=_('Qué pasó'))
        g.add(fila(datos.causa(c), _('Actualiza el sistema y vuelve a probar. Si sigue, repórtalo.')))
        cuando = [informe.fecha(t) for t in c.fechas[:5]]
        if len(c.fechas) > 5:
            cuando.append(_('y {veces} más').format(veces=datos.veces(len(c.fechas) - 5)))
        g.add(fila(_('Se cerró {veces}').format(veces=datos.veces(len(c.fechas))), '\n'.join(cuando)))
        p.add(g)
        antes = Adw.ExpanderRow(title=_('Qué cambió antes'), subtitle=_('Buscando…'), use_markup=False)

        def buscar():
            de = datos.paquete(c.ruta)
            try:
                return de, cambios.antes_de(c.fechas[-1], propio=de), ''
            except datos.NoSePudo as e:
                return de, [], str(e)

        def listo(valor, error):
            if error:
                antes.set_subtitle(str(error))
                de_quien.set_subtitle(_('No se pudo leer'))
                return
            de, lista, aviso = valor
            antes.set_subtitle(aviso or (_('En los 3 días antes del primer cierre: {cambios}. No siempre es la causa.').format(
                cambios=cambios.cuantos(lista)) if lista else _('Nada en los 3 días antes del primer cierre')))
            for t in informe.resumen_de(lista):
                antes.add_row(fila(t))
            de_quien.set_subtitle(de or _('No viene de un paquete del sistema'))
        g = Adw.PreferencesGroup()
        g.add(antes)
        p.add(g)
        g = Adw.PreferencesGroup()
        tecnico = Adw.ExpanderRow(title=_('Detalles técnicos'), subtitle=c.senal, use_markup=False)
        tecnico.add_row(fila(_('Archivo'), c.ruta or _('desconocido')))
        de_quien = fila(_('Paquete'), _('Buscando…'))
        tecnico.add_row(de_quien)
        en_hilo(buscar, listo)
        tecnico.add_row(Gtk.Label(
            label=c.mensaje, selectable=True, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, xalign=0,
            css_classes=['monospace', 'caption'], margin_start=12, margin_end=12, margin_top=12, margin_bottom=12))
        g.add(tecnico)
        g.add(boton(_('Crear informe'), self.abrir_informe))
        p.add(g)
        self.nav.push(pagina(c.programa, p))

    # ── Informe ──────────────────────────────────────────────────────────
    def abrir_informe(self):
        p = Adw.PreferencesPage()
        g = Adw.PreferencesGroup(
            title=_('¿Qué quieres incluir?'),
            description=_('Tapa tu usuario, claves, IP y correos. No se manda a ningún lado: '
                        'primero lo lees y tú decides.'))
        self.partes = {}
        for clave, (titulo, sub, marcada) in informe.PARTES.items():
            self.partes[clave] = Adw.SwitchRow(title=titulo, subtitle=sub, active=marcada)
            g.add(self.partes[clave])
        p.add(g)
        g = Adw.PreferencesGroup()
        g.add(boton(_('Ver informe'), self.ver_informe))
        g.add(boton(_('Resumen en código QR'), self.abrir_qr))
        p.add(g)
        self.nav.push(pagina(_('Crear informe'), p))

    def abrir_qr(self):
        def pintar(valor, _otra_vez):
            dibujo, aviso = CuadroQR(), Gtk.Label(wrap=True, css_classes=['dim-label'])
            texto = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                                 left_margin=12, right_margin=12, top_margin=12, bottom_margin=12)
            texto.update_property([Gtk.AccessibleProperty.LABEL], [_('Texto del código')])

            def dibujar(b):
                try:
                    dibujo.matriz = qr.matriz(b.get_text(b.get_start_iter(), b.get_end_iter(), False))
                    aviso.set_label(_('Escanéalo con la cámara del celular. No pasa por internet.'))
                except datos.NoSePudo as e:
                    dibujo.matriz = []      # mejor ninguno que uno con el texto de antes
                    aviso.set_label(str(e))
                dibujo.queue_draw()
            texto.get_buffer().connect('changed', dibujar)
            texto.get_buffer().set_text(valor)
            self.texto_qr, self.dibujo_qr = texto, dibujo
            caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            caja.append(Adw.Banner(title=_('Quien lo escanee ve este texto: borra lo que no quieras compartir'),
                                   revealed=True))
            caja.append(dibujo)
            caja.append(aviso)
            caja.append(Gtk.ScrolledWindow(child=texto, min_content_height=160))
            return caja
        self._abrir_leyendo(_('Código QR'), informe.resumen, pintar)

    def ver_informe(self):
        partes = {k for k, f in self.partes.items() if f.get_active()}
        hueco = Adw.Bin(child=cargando(_('Escribiendo el informe…')))
        self.nav.push(pagina(_('Tu informe'), hueco))
        en_hilo(lambda: informe.crear(partes), lambda valor, error: self._editor(hueco, valor, error))

    def _editor(self, hueco, valor, error):
        if error:
            hueco.set_child(Adw.StatusPage(icon_name='dialog-error-symbolic', title=_('No se pudo crear'),
                                           description=GLib.markup_escape_text(str(error))))
            return
        self.texto = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False,
                                  left_margin=12, right_margin=12, top_margin=12, bottom_margin=12)
        self.texto.update_property([Gtk.AccessibleProperty.LABEL], [_('Texto del informe')])
        self.texto.get_buffer().set_text(valor)
        # En una ventana angosta los botones pasan a otra línea.
        abajo = Adw.WrapBox(child_spacing=12, line_spacing=6, align=0.5, margin_top=12, margin_bottom=12,
                            margin_start=12, margin_end=12)
        acciones = [(_('Guardar…'), self.guardar), (_('Copiar'), self.copiar)]
        if self._reportes():
            acciones.insert(0, (_('Abrir página de reportes'), self.reportar))
        for letrero, f in acciones:
            b = Gtk.Button(label=letrero, css_classes=['suggested-action'] if f == self.copiar else [])
            b.connect('clicked', lambda _b, f=f: f())
            abajo.append(b)
        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        caja.append(Adw.Banner(title=_('Léelo y borra lo que no quieras compartir'), revealed=True))
        caja.append(Gtk.ScrolledWindow(child=self.texto, vexpand=True))
        caja.append(abajo)
        hueco.set_child(caja)

    def _contenido(self):
        b = self.texto.get_buffer()
        return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

    def copiar(self):
        self.get_clipboard().set(self._contenido())
        self.decir(_('Informe copiado.'))

    def guardar(self):
        def fin(dialogo, resultado):
            try:
                archivo = dialogo.save_finish(resultado)
            except GLib.Error as e:
                if not e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.decir(_('No se pudo guardar: {message}').format(message=e.message))
                return
            self.escribir(archivo)
        Gtk.FileDialog(initial_name=_('informe-churros.md')).save(self, None, fin)

    def escribir(self, archivo):
        try:
            archivo.replace_contents(self._contenido().encode(), None, False, Gio.FileCreateFlags.PRIVATE, None)
        except GLib.Error as e:
            self.decir(_('No se pudo guardar: {message}').format(message=e.message))
        else:
            self.decir(_('Guardado en {ruta}').format(ruta=archivo.get_parse_name()))

    @staticmethod
    def _reportes():
        try:
            return platform.freedesktop_os_release().get('BUG_REPORT_URL', '')
        except OSError:
            return ''

    def reportar(self):
        """Solo abre la página. El texto no viaja en el enlace."""
        def fin(lanzador, resultado):
            try:
                lanzador.launch_finish(resultado)
            except GLib.Error as e:
                self.decir(_('No se pudo abrir el navegador: {message}').format(message=e.message))
        self.copiar()
        Gtk.UriLauncher(uri=self._reportes()).launch(self, None, fin)


def principal():
    app = Adw.Application(application_id=APP_ID)

    def activar(app):
        ventana = app.get_active_window()
        if not ventana:
            css = Gtk.CssProvider()
            css.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            ventana = Ventana(app)
        ventana.present()
    app.connect('activate', activar)
    return app.run(None)
