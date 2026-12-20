import hashlib
import hmac

from sandbox_host.security import canonical_request, verify_signed_request


def _signed(body, secret, nonce, now):
    timestamp = str(now)
    digest = hashlib.sha256(body).hexdigest()
    config = "eyJjcHVfbGltaXQiOiIxLjAifQ"
    signature = hmac.new(
        secret.encode(),
        canonical_request(timestamp, nonce, digest, config),
        hashlib.sha256,
    ).hexdigest()
    return timestamp, digest, config, signature


def test_signed_request_is_accepted_once_and_replay_rejected(tmp_path):
    body = b"test archive"
    secret = "s" * 48
    values = _signed(body, secret, "nonce-1", 1_800_000_000)
    kwargs = dict(
        timestamp=values[0], nonce="nonce-1", body_sha256=values[1],
        config_header=values[2], signature=values[3], body=body,
        secret=secret, nonce_db=str(tmp_path / "nonce.sqlite3"), now=1_800_000_000,
    )
    assert verify_signed_request(**kwargs) is True
    assert verify_signed_request(**kwargs) is False


def test_tampered_body_is_rejected(tmp_path):
    body = b"original"
    secret = "s" * 48
    values = _signed(body, secret, "nonce-2", 1_800_000_000)
    assert verify_signed_request(
        timestamp=values[0], nonce="nonce-2", body_sha256=values[1],
        config_header=values[2], signature=values[3], body=b"tampered",
        secret=secret, nonce_db=str(tmp_path / "nonce.sqlite3"), now=1_800_000_000,
    ) is False


def test_stale_timestamp_is_rejected(tmp_path):
    body = b"archive"
    secret = "s" * 48
    values = _signed(body, secret, "nonce-3", 1_800_000_000)
    assert verify_signed_request(
        timestamp=values[0], nonce="nonce-3", body_sha256=values[1],
        config_header=values[2], signature=values[3], body=body,
        secret=secret, nonce_db=str(tmp_path / "nonce.sqlite3"), now=1_800_000_100,
    ) is False
