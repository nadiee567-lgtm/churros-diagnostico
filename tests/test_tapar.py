import unittest
from pathlib import Path

from churros_diagnostico.tapar import nombres_propios, tapar

YO = [('ana', '[usuario]'), ('laptop-ana', '[pc]')]

SECRETOS = [    # (texto, lo que no debe quedar)
    ('password=hunter2 ok', 'hunter2'),
    ('PASSWORD: "dos palabras"', 'palabras'),
    ('{"api_key": "abc123def"}', 'abc123def'),
    ('DB_PASSWORD=x9y8z7', 'x9y8z7'),
    ('contraseña: miperro', 'miperro'),
    ('mysql --password miperro -u x', 'miperro'),
    ('Authorization: Bearer abcdef123456', 'abcdef123456'),
    ('Authorization: Basic dXNlcjpwYXNz', 'dXNlcjpwYXNz'),
    ('git clone https://yo:claveta@example.com/r', 'claveta'),
    ('ghp_' + 'a1B2' * 9, 'a1B2a1B2'),
    ('eyJhbGciOiJI.eyJzdWIiOiIx.abc-_1', 'eyJzdWIi'),
    ('-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNz\nxyz\n-----END OPENSSH PRIVATE KEY-----', 'b3BlbnNz'),
    ('-----BEGIN PRIVATE KEY-----\ncortada', 'cortada'),
    ('desde 203.0.113.7:443', '203.0.113.7'),
    ('ip 2001:db8::1', '2001:db8'),
    ('GET http://203.0.113.7/x', '203.0.113.7'),
    ('escucha en [2001:db8::1]:443', '2001:db8'),
    ('fue 203.0.113.7.', '203.0.113.7'),
    ('red 192.168.1.0/24', '192.168'),
    ('ip fe80::1ff:fe23:4567:890a%wlan0', 'fe23'),
    ('ip ::ffff:203.0.113.7', '203.0.113'),
    ('wlan0 aa:BB:cc:dd:ee:ff', 'BB:cc'),
    ('correo ana.perez@example.com', 'perez'),
    ('Serial Number: PF2X91', 'PF2X91'),
    ('SSID="Casa de Ana"', 'Casa'),
    ('machine 0123456789abcdef0123456789abcdef', '0123456789abcdef'),
    ('disk 0a1b2c3d-1111-2222-3333-0123456789ab', '0a1b2c3d'),
    ('/home/ana/cosas en laptop-ana', 'ana'),
    ('Hola ANA_2', 'ANA'),
    ('mysql --password "dos palabras" -u x', 'palabras'),
    ('Authorization: Token abc123def456', 'abc123'),
    ("curl -H 'Authorization: ApiKey abc123def456' x", 'abc123'),
    ('[UFW BLOCK] MAC=3c:58:c2:11:22:33:a4:2b:b0:44:55:66:08:00 SRC=x', 'c2:11'),
    ('Authorization: Bearer abcdef123456 SSID="Casa de Ana"', 'Casa'),
    ('/org/bluez/hci0/dev_3C_58_C2_11_22_33', 'C2_11'),
    ('connect to address 2001:db8::1: Connection refused', '2001:db8'),
]

INTACTOS = [
    'a las 12:34:56 falló', 'getty@tty1.service', 'user@1000.service: Failed', '#0 0x00007f3a1c2b4d5e raise (libc.so.6)',
    'std::vector<int>::push_back', 'núcleo 6.12.48-amd64', 'escucha en 127.0.0.1:631 y ::1', 'banana', 'PID: 12',
    'gtk4 4.18.6+ds-2', 'http://example.com/a?b=1',
]


class Tapar(unittest.TestCase):
    def test_no_queda_nada_personal(self):
        for texto, secreto in SECRETOS:
            with self.subTest(texto):
                self.assertNotIn(secreto, tapar(texto, YO))

    def test_no_estropea_lo_util(self):
        for texto in INTACTOS:
            with self.subTest(texto):
                self.assertEqual(tapar(texto, YO), texto)

    def test_carpeta_personal(self):
        self.assertEqual(tapar(f'{Path.home()}/x', []), '~/x')

    def test_no_tapa_palabras_comunes(self):
        # Una PC que se llame «churros» no debe borrar «ChurrOS» del informe.
        self.assertFalse({p.casefold() for p, _ in nombres_propios()} & {'churros', 'root', 'debian'})

    def test_texto_enorme_no_se_traba(self):
        import time
        t = time.monotonic()
        tapar('a' * 50_000 + ' ' + 'clave-' * 5_000 + ':' * 5_000 + '1.' * 5_000 + 'x@' * 5_000, YO)
        self.assertLess(time.monotonic() - t, 5)
