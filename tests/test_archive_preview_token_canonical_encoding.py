import base64

import pytest

from app.documents import _decode_canonical_base64url


def test_canonical_base64url_accepts_unpadded_canonical_values():
    raw = b"preview-token-payload"
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    assert _decode_canonical_base64url(encoded) == raw


def test_canonical_base64url_rejects_nonzero_unused_bits():
    canonical = base64.urlsafe_b64encode(b"f").decode("ascii").rstrip("=")
    alias = canonical[:-1] + "x"
    with pytest.raises(ValueError, match="Non-canonical"):
        _decode_canonical_base64url(alias)


def test_canonical_base64url_rejects_padding_and_invalid_characters():
    with pytest.raises(ValueError, match="Malformed"):
        _decode_canonical_base64url("Zg==")
    with pytest.raises(ValueError, match="Malformed"):
        _decode_canonical_base64url("a+b/")
