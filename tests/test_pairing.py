from pairing import pairing


def test_verify_accepts_correct_secret():
    secret = pairing.generate_secret()
    h = pairing.hash_secret(secret)
    assert pairing.verify_secret(secret, h) is True


def test_verify_rejects_wrong_secret():
    secret = pairing.generate_secret()
    h = pairing.hash_secret(secret)
    assert pairing.verify_secret("wrong-secret", h) is False


def test_secrets_are_unique():
    a = pairing.generate_secret()
    b = pairing.generate_secret()
    assert a != b
