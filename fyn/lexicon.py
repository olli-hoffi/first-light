"""
lexicon — the bilingual species wish-list lexicon (Survey v4, W1/Q7b).

One dict, SPECIES: key -> entry. Names (EN + DE + aliases) power the wizard's
type-ahead; cues are lowercase substrings scanned against a note's haystack
(matching._haystack) to boost areas; experiences tags select experiences
(matching.relevant_experiences). `oneliner` is the hover explainer shown in the
survey — superlative claims are verify-flagged in Survey-v4-Redesign.md §14.
`wet_north` marks the species that force the Zambezi-strip conversation (R6).

This is a Python module (not YAML) on purpose: no parser, no I/O, typed dicts,
and the webapp serializes wizard_payload() straight to JSON for the type-ahead.
"""

SPECIES: dict[str, dict] = {
    "cheetah": {
        "names": ["cheetah", "gepard"],
        "group": "cats",
        "cues": ["cheetah", "carnivore", "okonjima", "africat", "otjiwarongo", "farmland"],
        "experiences": ["cheetah", "carnivore"],
        "oneliner": "A third of the world's wild cheetahs live here, most on farmland. Guaranteed at the conservation reserves; in the wild it's luck.",
        "wet_north": False,
    },
    "lion": {
        "names": ["lion", "löwe", "loewe"],
        "group": "cats",
        "cues": ["lion", "etosha", "desert lion", "hoanib"],
        "experiences": ["lion", "game drive"],
        "oneliner": "Reliable in Etosha. The desert lions of the northwest are an expedition, not a stop.",
        "wet_north": False,
    },
    "leopard": {
        "names": ["leopard"],
        "group": "cats",
        "cues": ["leopard", "okonjima", "erongo", "private reserve"],
        "experiences": ["leopard", "carnivore"],
        "oneliner": "Strongholds on private reserves; elsewhere you need luck and thorn-bush eyes.",
        "wet_north": False,
    },
    "elephant": {
        "names": ["elephant", "elefant", "desert elephant", "wüstenelefant", "wuestenelefant"],
        "group": "heavyweights",
        "cues": ["elephant", "etosha", "damaraland", "huab", "hoanib", "twyfelfontein"],
        "experiences": ["elephant"],
        "oneliner": "Etosha herds, or the desert-adapted giants walking dry riverbeds in Damaraland.",
        "wet_north": False,
    },
    "rhino": {
        "names": ["rhino", "rhinoceros", "nashorn", "black rhino", "spitzmaulnashorn", "white rhino", "breitmaulnashorn"],
        "group": "heavyweights",
        "cues": ["rhino", "okaukuejo", "palmwag", "save the rhino", "desert-adapted", "etosha"],
        "experiences": ["rhino", "tracking"],
        "oneliner": "The world's largest free-roaming black-rhino population. Floodlit waterholes by night, or tracked on foot at dawn.",
        "wet_north": False,
    },
    "giraffe": {
        "names": ["giraffe", "giraffen", "oryx", "gemsbok", "springbok", "springbock", "zebra", "kudu", "antelope", "antilope"],
        "group": "heavyweights",
        "cues": ["giraffe", "oryx", "springbok", "zebra", "plains game", "kudu"],
        "experiences": ["game drive"],
        "oneliner": "Anywhere with a horizon. The oryx is the desert's mascot.",
        "wet_north": False,
    },
    "seal": {
        "names": ["seal", "seals", "robbe", "robben", "pelzrobbe", "cape fur seal"],
        "group": "coast",
        "cues": ["seal", "cape cross", "pelican point", "walvis"],
        "experiences": ["marine", "kayak"],
        "oneliner": "One of the largest colonies on earth at Cape Cross — tens of thousands at once. You'll smell it before you see it.",
        "wet_north": False,
    },
    "dolphin": {
        "names": ["dolphin", "delfin", "delphin", "whale", "wal", "humpback"],
        "group": "coast",
        "cues": ["dolphin", "whale", "marine cruise", "walvis bay", "pelican"],
        "experiences": ["marine", "cruise"],
        "oneliner": "From a boat out of Walvis Bay, with pelicans freeloading on deck.",
        "wet_north": False,
    },
    "flamingo": {
        "names": ["flamingo", "flamingos"],
        "group": "coast",
        "cues": ["flamingo", "lagoon", "walvis bay", "sandwich harbour", "ramsar"],
        "experiences": ["birding", "lagoon"],
        "oneliner": "Thousands on the Walvis Bay lagoon, pink against the fog.",
        "wet_north": False,
    },
    "hippo": {
        "names": ["hippo", "hippopotamus", "flusspferd", "nilpferd", "crocodile", "krokodil", "croc"],
        "group": "wet_north",
        "cues": ["hippo", "crocodile", "zambezi", "kavango", "okavango", "kwando", "chobe"],
        "experiences": ["boat", "mokoro", "river"],
        "oneliner": "Perennial rivers only — the Zambezi strip. A different trip from the desert loop.",
        "wet_north": True,
    },
    "buffalo": {
        "names": ["buffalo", "büffel", "bueffel"],
        "group": "wet_north",
        "cues": ["buffalo", "zambezi", "floodplain", "waterberg"],
        "experiences": ["game drive"],
        "oneliner": "Floodplains of the Zambezi strip, and Waterberg. Nowhere else in the country.",
        "wet_north": True,
    },
    "wild_dog": {
        "names": ["wild dog", "wildhund", "african wild dog", "painted dog", "painted wolf"],
        "group": "wet_north",
        "cues": ["wild dog", "khaudum", "zambezi"],
        "experiences": ["game drive"],
        "oneliner": "Khaudum and the strip, and rare even there. The honest answer is: maybe.",
        "wet_north": True,
    },
    "brown_hyena": {
        "names": ["brown hyena", "hyena", "hyäne", "schabrackenhyäne", "strandwolf"],
        "group": "connoisseur",
        "cues": ["brown hyena", "lüderitz", "luderitz", "skeleton coast"],
        "experiences": ["tracking"],
        "oneliner": "The coast's ghost. Lüderitz and the Skeleton Coast at dawn.",
        "wet_north": False,
    },
    "pangolin": {
        "names": ["pangolin", "schuppentier", "aardvark", "erdferkel", "meerkat", "erdmännchen", "erdmaennchen", "suricate"],
        "group": "connoisseur",
        "cues": ["pangolin", "aardvark", "meerkat", "kalahari", "night drive"],
        "experiences": ["night drive"],
        "oneliner": "Night, luck, and more luck. Some private reserves will try with you.",
        "wet_north": False,
    },
    "wild_horse": {
        "names": ["wild horse", "wild horses", "wildpferd", "wildpferde", "namib horses"],
        "group": "connoisseur",
        "cues": ["wild horse", "garub", "aus"],
        "experiences": [],
        "oneliner": "Feral, photogenic, and clinging on at Garub near Aus.",
        "wet_north": False,
    },
}


def match_term(term: str) -> str | None:
    """Map one free-typed term (EN or DE) to a species key, or None."""
    t = (term or "").strip().lower()
    if not t:
        return None
    if t in SPECIES:
        return t
    if len(t) < 3:                      # too short to substring-match safely
        return None
    for key, entry in SPECIES.items():
        if any(t == n or t in n or n in t for n in entry["names"]):
            return key
    return None


def parse_wishlist(raw: list[str]) -> tuple[list[str], list[str]]:
    """Split submitted terms into (matched species keys, unmatched leftovers).
    Preserves order, dedupes keys; leftovers keep the traveller's own words."""
    keys: list[str] = []
    leftovers: list[str] = []
    for term in raw:
        key = match_term(term)
        if key and key not in keys:
            keys.append(key)
        elif not key and term.strip():
            leftovers.append(term.strip())
    return keys, leftovers


def wizard_payload() -> list[dict]:
    """The lexicon as the wizard's type-ahead dataset (JSON-serializable)."""
    return [
        {"key": k, "names": e["names"], "group": e["group"], "oneliner": e["oneliner"]}
        for k, e in SPECIES.items()
    ]


def species_cues(keys: list[str]) -> dict[str, list[str]]:
    """key -> haystack cue list, for the matcher. Unknown keys are ignored."""
    return {k: SPECIES[k]["cues"] for k in keys if k in SPECIES}


def species_experience_cues(keys: list[str]) -> list[str]:
    """Flat experience-selection cues for the picked species (deduped, ordered)."""
    out: list[str] = []
    for k in keys:
        for cue in SPECIES.get(k, {}).get("experiences", []):
            if cue not in out:
                out.append(cue)
    return out


def wants_wet_north(keys: list[str]) -> bool:
    return any(SPECIES.get(k, {}).get("wet_north") for k in keys)
