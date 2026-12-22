from vat import clean_vat, find_vats, norm_name, valid_checksum


def test_checksum():
    assert valid_checksum("220430231")      # Tesco, old series
    assert valid_checksum("358001225")      # seen in the Peppol directory
    assert not valid_checksum("220430232")
    assert not valid_checksum("000000000")
    # The checksum leaves about 2 in 97 random numbers standing.
    assert 0.018 < sum(valid_checksum(f"{n:09d}") for n in range(10**8, 10**8 + 97000)) / 97000 < 0.023


def test_clean():
    assert clean_vat("GB 220 4302 31") == "220430231"
    assert clean_vat("Not set") is None
    assert clean_vat(None) is None


def test_find():
    assert find_vats("VAT Reg No: GB 220 4302 31, Tel 0207 123 4567") == {"220430231"}
    assert find_vats("Company number 220430231") == set()   # no VAT label


def test_names():
    assert norm_name("The Acme & Sons Limited") == norm_name("ACME AND SONS LTD.")
    assert norm_name("Acme Ltd") != norm_name("Acme LLP")


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
