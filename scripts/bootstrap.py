"""Create local secrets and a self-signed leaf for the loopback server."""

import ipaddress
import secrets
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
CERT = ROOT / "certs" / "cert.pem"
KEY = CERT.with_name("key.pem")
HOST = ipaddress.ip_address("127.0.0.1")


def ensure_secrets():
    if not ENV.exists():
        if (ROOT / "v2-secure" / "bank.sqlite3").exists():
            raise SystemExit("Restore the original .env for the existing database.")
        with ENV.open("x", encoding="ascii") as stream:
            stream.write(f"SECRET_KEY={secrets.token_hex(48)}\n")
            stream.write(f"OTP_ENCRYPTION_KEY={Fernet.generate_key().decode('ascii')}\n")
            stream.write("DEMO_OTP_CONSOLE=0\n")
        ENV.chmod(0o600)
        print("Generated independent session and OTP storage keys.")
    values = dotenv_values(ENV, interpolate=False)
    if len(values.get("SECRET_KEY") or "") < 64:
        raise SystemExit("Missing or short SECRET_KEY in .env. Recover the original keys.")
    Fernet(values.get("OTP_ENCRYPTION_KEY") or "")


def ensure_certificate():
    CERT.parent.mkdir(exist_ok=True)
    now = datetime.now(UTC)
    if CERT.exists() != KEY.exists():
        raise SystemExit("Incomplete TLS pair. Recover or archive both PEM files before setup.")
    if CERT.exists():
        cert = x509.load_pem_x509_certificate(CERT.read_bytes())
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(CERT, KEY)
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        if HOST not in san.get_values_for_type(x509.IPAddress):
            raise SystemExit("Existing certificate is missing the loopback IP SAN.")
        if cert.not_valid_after_utc > now + timedelta(days=7):
            print("Keeping current loopback certificate.")
            return
        key = serialization.load_pem_private_key(KEY.read_bytes(), password=None)
    else:
        key = ec.generate_private_key(ec.SECP256R1())
        with KEY.open("xb") as stream:
            stream.write(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        KEY.chmod(0o600)
    name = x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ApexTrust Bank Lab"),
            x509.NameAttribute(NameOID.COMMON_NAME, str(HOST)),
        ]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(HOST)]), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    CERT.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(CERT, KEY)
    print("Created a local self-signed TLS certificate for 127.0.0.1.")


if __name__ == "__main__":
    ensure_secrets()
    ensure_certificate()
