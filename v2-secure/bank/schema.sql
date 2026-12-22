-- Only fixed schema statements run here. Requests never supply script text.
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80),
    email TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK(length(email) BETWEEN 3 AND 254),
    password_hash TEXT NOT NULL CHECK(password_hash LIKE '$argon2id$%'),
    otp_encrypted BLOB NOT NULL,
    last_totp_step INTEGER NOT NULL DEFAULT -1,
    role TEXT NOT NULL DEFAULT 'customer' CHECK(role IN ('customer','admin'))
) STRICT;

CREATE TABLE accounts (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
    number TEXT NOT NULL UNIQUE CHECK(length(number)=10 AND number NOT GLOB '*[^0-9]*'),
    balance_cents INTEGER NOT NULL DEFAULT 0 CHECK(balance_cents BETWEEN 0 AND 999999999999),
    frozen INTEGER NOT NULL DEFAULT 0 CHECK(frozen IN (0,1))
) STRICT;

CREATE TABLE transactions (
    id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    amount_cents INTEGER NOT NULL CHECK(amount_cents <> 0),
    description TEXT NOT NULL CHECK(length(description) BETWEEN 1 AND 120),
    counterparty TEXT NOT NULL,
    transfer_ref TEXT,
    created_at INTEGER NOT NULL,
    UNIQUE (account_id, transfer_ref)
) STRICT;
CREATE INDEX activity ON transactions(account_id, created_at DESC, id DESC);

CREATE TABLE support_notes (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 1000),
    created_at INTEGER NOT NULL
) STRICT;
CREATE INDEX notes_by_user ON support_notes(user_id, created_at DESC);

CREATE TABLE audit_logs (
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    ip TEXT NOT NULL,
    created_at INTEGER NOT NULL
) STRICT;

-- An account tag is an HMAC of normalized email. Failed attempts also cover unknown names.
CREATE TABLE login_attempts (
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    account_tag TEXT NOT NULL,
    ip TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('password','otp')),
    created_at INTEGER NOT NULL,
    cleared INTEGER NOT NULL DEFAULT 0 CHECK(cleared IN (0,1)),
    account_until INTEGER NOT NULL DEFAULT 0,
    ip_until INTEGER NOT NULL DEFAULT 0
) STRICT;
CREATE INDEX failed_account ON login_attempts(account_tag, created_at);
CREATE INDEX failed_address ON login_attempts(ip, created_at);

-- Only digests of the cryptographic session handles are stored here.
CREATE TABLE auth_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    stage TEXT NOT NULL CHECK(stage IN ('mfa','active')),
    issued_at INTEGER NOT NULL,
    last_seen INTEGER NOT NULL
) STRICT;
CREATE INDEX sessions_by_user ON auth_sessions(user_id);
