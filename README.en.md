# Diagnostics (prototype for ChurrOS)

[Español](README.md)

It tells you what is wrong with your PC, which programs crashed and why, and prepares a report to ask for help.
The idea comes from [mintreport](https://github.com/linuxmint/mintreport), written from scratch in Python, GTK 4
and libadwaita. The report follows
[issue #337](https://github.com/ChurrOS-GNU-Linux/ChurrOS/issues/337).

![What changed, shutdowns, history and QR code](docs/screens.png)

The data in the screenshots is made up.

## Using it

```sh
./churros-diagnostico               # the window
./churros-diagnostico problems      # without a desktop (server edition)
./churros-diagnostico crashes
./churros-diagnostico activity      # what uses the most memory and processor
./churros-diagnostico changes       # what was installed and what began to fail, day by day
./churros-diagnostico shutdowns     # when it shut down abruptly and what was going on
./churros-diagnostico history       # how the battery, disk and startup have been doing
./churros-diagnostico compare --save    # when the PC works well
./churros-diagnostico compare           # when it fails: what is different
./churros-diagnostico qrcode        # summary as a QR code, without internet
./churros-diagnostico hardware      # BIOS, battery, temperatures, USB and devices
./churros-diagnostico report > report.md
```

It appears in Spanish or English depending on the language of the PC; any other language gets English. To force
it: `LANGUAGE=en ./churros-diagnostico`.

It needs `python3-gi`, `gir1.2-adw-1` and systemd on Debian 13; `python-gobject` and `libadwaita` on Arch.
Optional: `pciutils` (devices and drivers), `usbutils` (USB names), `udisks2` (disk health), NetworkManager
(internet) and `libqrencode4` (QR code; `qrencode` on Arch).

**Debian does not ship `systemd-coredump`.** Without that package crashes are not recorded, and the app says so.

The checks for running out of memory, abrupt shutdowns and startup time need to read the system journal: the user must be in the
`systemd-journal` (or `adm`) group. Otherwise the app says it could not check.

## What it checks

- **Disk:** space and health (SMART).
- **System:** failed services, pending restart, unfinished installations, automatic time, internet.
- **Programs:** the ones that crash often and the ones closed because memory ran out.
- **PC:** free memory, worn battery, heat, devices without a driver and abrupt shutdowns.
- **Over time:** whether the battery wears out fast, the disk will fill up or the PC takes longer to start.

Anything it could not check is listed separately: it never counts as good.

## Privacy

- It changes nothing in the system, asks for no password and does not use the internet.
- The only things it writes on its own are its history and what you save to compare, in
  `~/.local/state/churros-diagnostico/`. Only your user can read it and it stays on the PC. You can delete it.
- The QR code is made on the PC. Whoever scans it sees the text shown below it, which you can edit first.
- The report is not sent: you choose what goes in, read it, edit it, and copy or save it.
- It hides the user, PC name, keys, IP and MAC addresses, emails, Wi-Fi networks and identifiers. It cannot
  recognize everything: read the report before you share it.

## Limits

- Without administrator rights you only see the crashes of your own user.
- The cause of a crash comes from its signal: it tells the kind of failure, not the line in the program.
- The stack trace only appears if systemd-coredump keeps dumps. It was tested with a sample, not a real crash.
- “What changed” matches dates; it does not prove that a package is the cause.
- Battery and disk history starts the day you open the app: nothing runs in the background.
- On Fedora it cannot tell whether a package is new or what was removed.
- Memory used by programs of other users is approximate.
- Heat, worn battery, running out of memory, devices without a driver, trends and shutdowns not caused by suspend were
  tested with sample data.
- Not tested yet: installed ChurrOS, full Plasma, Xfce and Niri sessions, Arch and ARM.

## Tests

```sh
/usr/bin/python3 -m unittest discover -s tests -t .
```

## License

[GPL-3.0-only](LICENSE), the same as ChurrOS. © 2026 nadiee567.

You may use, share and change it. If you distribute it, keep the credits and this license, say what you changed and
provide the source code.
