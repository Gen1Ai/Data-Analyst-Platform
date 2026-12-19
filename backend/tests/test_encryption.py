from app.core.encryption import decrypt, encrypt, mask_api_key


def test_roundtrip():
    payload = {"api_key": "sk-ant-supersecret0001234567890", "base_url": None}
    blob = encrypt(payload)
    assert "supersecret" not in blob  # never plaintext
    out = decrypt(blob)
    assert out == payload


def test_masking():
    assert mask_api_key("sk-ant-abcdef123456789").endswith("789")
    assert mask_api_key("abc") == "***"
