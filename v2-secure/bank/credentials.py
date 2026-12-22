"""Single configuration for Argon2id, OTP storage and credential validation."""

import re
import string

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from argon2.low_level import Type
from flask import current_app

HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, type=Type.ID)
EMAIL = re.compile(
    r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@"
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
)


def valid_email(value):
    local = value.partition("@")[0]
    return (
        len(value) <= 254
        and EMAIL.fullmatch(value) is not None
        and not local.startswith(".")
        and not local.endswith(".")
        and ".." not in local
    )


def strong_password(value):
    return (
        12 <= len(value) <= 128
        and value.isprintable()
        and any(ch.isupper() for ch in value)
        and any(ch.islower() for ch in value)
        and any(ch.isdecimal() for ch in value)
        and any(ch in string.punctuation for ch in value)
    )


def verify_password(encoded, password):
    try:
        return HASHER.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def make_otp():
    key = pyotp.random_base32()
    encrypted = current_app.extensions["otp_cipher"].encrypt(key.encode("ascii"))
    return key, encrypted


def totp(user):
    raw = current_app.extensions["otp_cipher"].decrypt(user["otp_encrypted"])
    return pyotp.TOTP(raw.decode("ascii"), digits=6, interval=30)
