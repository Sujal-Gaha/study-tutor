from study_tutor.auth.passwords import dummy_hash, hash_password, verify_password


def test_hash_and_verify_round_trip() -> None:
    hashed = hash_password("correct horse")
    assert hashed != "correct horse"
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong horse", hashed)


def test_malformed_hash_is_rejected() -> None:
    assert not verify_password("correct horse", "not-a-bcrypt-hash")


def test_dummy_hash_never_matches_and_is_cached() -> None:
    assert dummy_hash() is dummy_hash()
    assert not verify_password("", dummy_hash())
