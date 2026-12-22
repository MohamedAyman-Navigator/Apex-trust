# ApexTrust local certificate

I authorize this self-signed leaf only for the fictional HTTPS service on `127.0.0.1:8443`. Setup uses [cryptography](../scripts/bootstrap.py) to create `cert.pem` and `key.pem`. The certificate includes the loopback IP in its subject alternative name and permits server authentication. The private key must remain on this workstation.

To compare the SHA-256 certificate fingerprint with the one displayed by your browser, run the following from the repository root.

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from cryptography import x509; from cryptography.hazmat.primitives import hashes; cert=x509.load_pem_x509_certificate(Path('certs/cert.pem').read_bytes()); print(cert.fingerprint(hashes.SHA256()).hex(':').upper())"
```

Confirm the fingerprint, validity dates and exact IP before using the classroom site. Stop if they differ. The certificate viewer’s SHA-256 certificate fingerprint is distinct from the file checksum of a PEM text file. The [configuration checker](../scripts/check_headers.py) validates the server against the local certificate in its own TLS context. No system trust store is changed.

If the certificate is close to expiry, stop the listener and run setup again. If one PEM file is missing, recover the matching pair or move the remaining file to protected archival storage before generating a replacement. Never share `key.pem`. I require a managed certificate, a trusted domain and approved key storage for any public release.
