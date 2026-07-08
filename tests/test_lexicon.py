"""
The species lexicon (Survey v4, W1/Q7b): free-typed terms in English or German
must resolve to species keys deterministically, with honest leftovers.
"""

from fyn.lexicon import SPECIES, match_term, parse_wishlist, wants_wet_north, wizard_payload


def test_matches_english_and_german_names():
    assert match_term("Cheetah") == "cheetah"
    assert match_term("gepard") == "cheetah"
    assert match_term("Erdmännchen") == "pangolin"
    assert match_term("Nashorn") == "rhino"


def test_unknown_terms_return_none():
    assert match_term("tiger") is None
    assert match_term("") is None


def test_parse_wishlist_splits_matched_and_leftovers():
    keys, leftovers = parse_wishlist(["Gepard", "tiger", "rhino", "cheetah"])
    assert keys == ["cheetah", "rhino"]
    assert leftovers == ["tiger"]


def test_wet_north_species_flag():
    assert wants_wet_north(["hippo"]) is True
    assert wants_wet_north(["cheetah", "seal"]) is False


def test_wizard_payload_carries_oneliners():
    payload = wizard_payload()
    assert all(p["oneliner"] for p in payload)
    assert {"key", "names", "group", "oneliner"} <= set(payload[0])


def test_every_species_entry_is_complete():
    for key, entry in SPECIES.items():
        assert entry["names"], key
        assert entry["cues"], key
        assert isinstance(entry["wet_north"], bool), key
