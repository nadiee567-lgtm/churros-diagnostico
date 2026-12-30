# Diagnostics (prototype for ChurrOS)

[Español](README.md)

It tells you what is wrong with your PC, which programs crashed and why, and prepares a report to ask for help.
The idea comes from [mintreport](https://github.com/linuxmint/mintreport), written from scratch in Python, GTK 4
and libadwaita. The report follows
[issue #337](https://github.com/ChurrOS-GNU-Linux/ChurrOS/issues/337).

## Using it

```sh
./churros-diagnostico               # the window
./churros-diagnostico problems      # without a desktop (server edition)
./churros-diagnostico crashes
./churros-diagnostico activity      # what uses the most memory and processor
./churros-diagnostico hardware      # BIOS, battery, temperatures, USB and devices
./churros-diagnostico report > report.md
```

It appears in Spanish or English depending on the language of the PC; any other language gets English. To force
it: `LANGUAGE=en ./churros-diagnostico`.

It needs `python3-gi`, `gir1.2-adw-1` and systemd on Debian 13; `python-gobject` and `libadwaita` on Arch.
Optional: `pciutils` (devices and drivers), `usbutils` (USB names), `udisks2` (disk health) and NetworkManager
(internet).

**Debian does not ship `systemd-coredump`.** Without that package crashes are not recorded, and the app says so.

The checks for running out of memory and abrupt shutdowns need to read the system journal: the user must be in the
`systemd-journal` (or `adm`) group. Otherwise the app says it could not check.

## What it checks

- **Disk:** space and health (SMART).
- **System:** failed services, pending restart, unfinished installations, automatic time, internet.
- **Programs:** the ones that crash often and the ones closed because memory ran out.
- **PC:** free memory, worn battery, heat, devices without a driver and abrupt shutdowns.

Anything it could not check is listed separately: it never counts as good.

## Privacy

- Read-only. It changes nothing, asks for no password and does not use the internet.
- The report is not sent: you choose what goes in, read it, edit it, and copy or save it.
- It hides the user, PC name, keys, IP and MAC addresses, emails, Wi-Fi networks and identifiers. It cannot
  recognize everything: read the report before you share it.

## Limits

- Without administrator rights you only see the crashes of your own user.
- The cause of a crash comes from its signal: it tells the kind of failure, not the line in the program.
- The stack trace only appears if systemd-coredump keeps dumps. It was tested with a sample, not a real crash.
- Memory used by programs of other users is approximate.
- Heat, worn battery, running out of memory and devices without a driver were tested with sample data.
- Not tested yet: installed ChurrOS, full Plasma, Xfce and Niri sessions, Arch and ARM.

## Tests

```sh
/usr/bin/python3 -m unittest discover -s tests -t .
```
