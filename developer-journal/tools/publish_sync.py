#!/usr/bin/env python3
"""Publish encrypted Developer Journal content for the registered device."""
import base64
import datetime
import hashlib
import json
import secrets
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app/src/main/assets/journal.json"
TARGET = ROOT / "data/sync.json"
DEVICE_PUBLIC_KEY_B64 = "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAjtkzkU1yysRzaLjlecrltwNaSexBs35DzwJ/i8B8PhKGYipJgPqvqxjGwBxEAl3UfKHBvonND4joLrWB0NABfHsOYbecKpl5cjVr/cpgFbC0I6F6HAFcn1TwSjGwayBXEwdrqVmtl72gk9POC6gOu7/ZlFPTP+BCJoH0z15uNSKXvMhxl4IlKcifL3bL+qqCee7PRFx43k+MrmkrJEYbzwzWnaoUTrZe8DEuNguSA66K6Ea6fQ7hiAQeQYfcefUY8u69qAJYyAtUPFdjzMd1OfdUgvnyE+yqthjK1kAPBtwEIHwozoDIMkn7cC59UPEfIcEF+CSNJLg4STM/IAs1tQIDAQAB"
EXPECTED_DEVICE_ID = "c0daacd143e92b16e0599b2d"

def b64(data):
    return base64.b64encode(data).decode("ascii")

def main():
    source = SOURCE.read_bytes()
    data = json.loads(source)
    assert data["schema"] == 1
    ids = [(s["id"], a["id"]) for s in data["sections"] for c in s["chapters"] for a in c["articles"]]
    assert len(ids) == len(set(ids)), "Duplicate article IDs"
    assert all(a["title"] and a["text"] for s in data["sections"] for c in s["chapters"] for a in c["articles"])
    old = json.loads(TARGET.read_text(encoding="utf-8"))
    assert old["schema"] == 1 and old["cipher"] == "AES-256-GCM"
    assert set(old["recipients"]) == {EXPECTED_DEVICE_ID}, "Unknown recipients require their own public keys"
    content_hash = hashlib.sha256(source).hexdigest()
    if old.get("sourceSha256") == content_hash:
        print("Journal content unchanged; encrypted revision remains", old["revision"])
        return
    pub_der = base64.b64decode(DEVICE_PUBLIC_KEY_B64, validate=True)
    kid = hashlib.sha256(pub_der).hexdigest()[:24]
    assert kid == EXPECTED_DEVICE_ID, "Device public key mismatch"
    pubkey = serialization.load_der_public_key(pub_der)
    content_key = secrets.token_bytes(32)
    nonce = secrets.token_bytes(12)
    cipher_text = AESGCM(content_key).encrypt(nonce, source, None)
    wrapped = pubkey.encrypt(
        content_key,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA1()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    envelope = {
        "schema": 1,
        "revision": int(old["revision"]) + 1,
        "cipher": "AES-256-GCM",
        "nonce": b64(nonce),
        "data": b64(cipher_text),
        "recipients": {kid: b64(wrapped)},
        "articleCount": len(ids),
        "publishedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sourceSha256": content_hash,
    }
    TARGET.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Encrypted journal publication ready:", envelope["revision"], "articles:", len(ids))

if __name__ == "__main__":
    main()
