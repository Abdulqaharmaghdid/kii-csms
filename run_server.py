"""Start the KII Central Store web server (PC browsers + phone browsers share it).

    python run_server.py                 # local http://localhost:8000  and  LAN https://<pc-ip>:8443
    python run_server.py --port 9000 --https-port 9443
    python run_server.py --no-https

Phones need the HTTPS address to use the camera scanner (browser security rule).
The certificate is self-signed: on first visit tap "Advanced → Proceed".
"""
import argparse
import asyncio
import datetime
import ipaddress
import os
import socket
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

import uvicorn

DATA = Path(os.environ.get("KII_DATA_DIR", Path(__file__).resolve().parent / "data"))

if sys.version_info < (3, 11):
    print("WARNING: Python 3.11 or newer is required by the current dependencies. "
          "Please install Python 3.12/3.13 and recreate the virtual environment.", file=sys.stderr)


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def ensure_cert(ip: str) -> tuple[str, str]:
    """Create (or refresh when the PC's IP changes) a self-signed certificate for the LAN address."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    DATA.mkdir(parents=True, exist_ok=True)
    cert_p, key_p, ip_p = DATA / "cert.pem", DATA / "key.pem", DATA / "cert.ip"
    if cert_p.exists() and key_p.exists() and ip_p.exists() and ip_p.read_text() == ip:
        return str(cert_p), str(key_p)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "KII Central Store"),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Kurdistan Innovation Institute")])
    sans = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    if ip != "127.0.0.1":
        sans.append(x509.IPAddress(ipaddress.ip_address(ip)))
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .sign(key, hashes.SHA256()))
    key_p.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                        serialization.NoEncryption()))
    try:
        key_p.chmod(0o600)
    except OSError:
        pass
    cert_p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ip_p.write_text(ip)
    return str(cert_p), str(key_p)


async def serve(args):
    ip = lan_ip()
    servers = []
    print("\n  ╔══ KII Central Store ══════════════════════════════════════════")
    if not args.no_http:
        os.environ["KII_HTTP_PORT"] = str(args.port)
        servers.append(uvicorn.Server(uvicorn.Config("server.main:app", host=args.http_host, port=args.port, log_level="warning")))
        print(f"  ║  This PC      : http://localhost:{args.port}")
        if args.http_host not in {"127.0.0.1", "localhost", "::1"}:
            print(f"  ║  Other PCs    : http://{ip}:{args.port}  (trusted networks only)")
    if not args.no_https:
        os.environ["KII_HTTPS_PORT"] = str(args.https_port)
        cert, key = ensure_cert(ip)
        servers.append(uvicorn.Server(uvicorn.Config("server.main:app", host=args.https_host, port=args.https_port,
                                                     ssl_certfile=cert, ssl_keyfile=key, log_level="warning")))
        print(f"  ║  Phones / LAN : https://{ip}:{args.https_port}")
    if not servers:
        raise SystemExit("Both HTTP and HTTPS are disabled; nothing to serve")
    print("  ║  Plain HTTP is local-only by default; use HTTPS on the network.")
    print("  ╚═══════════════════════════════════════════════════════════════\n", flush=True)
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--http-host", default="127.0.0.1", help="HTTP bind address (use 0.0.0.0 only on a trusted LAN)")
    ap.add_argument("--https-host", default="0.0.0.0", help="HTTPS bind address")  # nosec B104
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--https-port", type=int, default=8443)
    ap.add_argument("--no-http", action="store_true")
    ap.add_argument("--no-https", action="store_true")
    a = ap.parse_args()
    asyncio.run(serve(a))
