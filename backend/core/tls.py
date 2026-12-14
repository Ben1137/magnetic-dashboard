"""Self-signed HTTPS certificate for the dashboard when IT has not issued one.

  python -m core.tls                 -> names from config.ini [server] public_names
  python -m core.tls geophyse1 geophyse1.mapi.local

Writes server/certs/geomag.crt + geomag.key and points config.ini [server] at them.
Browsers warn about a self-signed certificate until it is trusted (IT can push geomag.crt
to the org machines, or replace both files with a certificate from the org CA - same file names).
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import os
import sys

from core.auth import _set_option
from core.config import BASE, read_config

CERT_DIR = os.path.join(BASE, "server", "certs")


def make(names: list[str], days: int = 825) -> tuple[str, str]:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    alt = []
    for n in names + ["localhost", "127.0.0.1"]:
        try:
            alt.append(x509.IPAddress(ipaddress.ip_address(n)))
        except ValueError:
            alt.append(x509.DNSName(n))
    subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0] if names else "localhost"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Survey of Israel - GeoMag dashboard")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subj).issuer_name(subj).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    os.makedirs(CERT_DIR, exist_ok=True)
    crt, kf = os.path.join(CERT_DIR, "geomag.crt"), os.path.join(CERT_DIR, "geomag.key")
    with open(kf, "wb") as fh:
        fh.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    with open(crt, "wb") as fh:
        fh.write(cert.public_bytes(serialization.Encoding.PEM))
    return crt, kf


if __name__ == "__main__":
    names = sys.argv[1:] or [n.strip() for n in read_config().get("server", "public_names", fallback="").split(",") if n.strip()]
    if not names:
        sys.exit("give the server names: python -m core.tls geophyse1 geophyse1.mapi.local  (or set [server] public_names)")
    crt, kf = make(names)
    _set_option("server", "ssl_certfile", os.path.relpath(crt, BASE))
    _set_option("server", "ssl_keyfile", os.path.relpath(kf, BASE))
    print(f"certificate for {', '.join(names)}:\n  {crt}\n  {kf}\nconfig.ini [server] updated.")
