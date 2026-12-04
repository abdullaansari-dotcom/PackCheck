from app import auth


def test_phone_normalising():
    assert auth.normalize_phone("98765 43210") == "+919876543210"
    assert auth.normalize_phone("+91-98765-43210") == "+919876543210"
    assert auth.normalize_phone("09876543210") == "+919876543210"
    assert auth.normalize_phone("12345") is None
    assert auth.normalize_phone("5876543210") is None  # Indian mobiles start with 6-9


def test_password_hash_roundtrip():
    h = auth.hash_password("correct horse")
    assert auth.verify_password("correct horse", h) and not auth.verify_password("wrong", h)
    assert h != auth.hash_password("correct horse")  # salted
    assert not auth.verify_password("x", "garbage")


def test_token_valid_expired_tampered():
    t = auth.make_token("user-1", now=1_000_000)
    assert auth.user_from_token(t, now=1_000_100) == "user-1"
    assert auth.user_from_token(t, now=1_000_000 + 31 * 86400) is None  # expired
    assert auth.user_from_token(t[:-3] + "AAA", now=1_000_100) is None  # tampered
    assert auth.user_from_token("", None) is None and auth.user_from_token(None) is None
