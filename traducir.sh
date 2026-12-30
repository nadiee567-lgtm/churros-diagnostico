#!/bin/sh
# Junta los textos del código con las traducciones de po/ y las compila. Necesita el paquete gettext.
set -e
cd "$(dirname "$(readlink -f "$0")")"
P=churros-diagnostico
xgettext -L Python --from-code=UTF-8 -k_ -kngettext:1,2 --no-location --package-name=$P -o - churros_diagnostico/*.py |
    sed -e '/^"POT-Creation-Date/d' -e 's/, python-format//' -e '/^#$/d' > po/$P.pot     # «100 % es» no es un formato
for po in po/*.po; do
    idioma=$(basename "$po" .po)
    msgmerge -q --no-fuzzy-matching --backup=none -U "$po" po/$P.pot
    mkdir -p "churros_diagnostico/locale/$idioma/LC_MESSAGES"
    msgfmt -c --statistics -o "churros_diagnostico/locale/$idioma/LC_MESSAGES/$P.mo" "$po"
done
