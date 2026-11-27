"""Map a Greek trial site to one of the 13 administrative regions.

Order: postcode prefix first (most reliable), then a normalized city dictionary, else "unknown".
Unknown regions are fail-open in search: such sites never cause a trial to be filtered out.
"""

from __future__ import annotations

import re
import unicodedata

REGIONS: dict[str, dict[str, str]] = {
    "attica": {"en": "Attica", "el": "Αττική"},
    "central_macedonia": {"en": "Central Macedonia", "el": "Κεντρική Μακεδονία"},
    "thessaly": {"en": "Thessaly", "el": "Θεσσαλία"},
    "crete": {"en": "Crete", "el": "Κρήτη"},
    "western_greece": {"en": "Western Greece", "el": "Δυτική Ελλάδα"},
    "epirus": {"en": "Epirus", "el": "Ήπειρος"},
    "eastern_macedonia_thrace": {"en": "Eastern Macedonia and Thrace", "el": "Ανατολική Μακεδονία και Θράκη"},
    "central_greece": {"en": "Central Greece", "el": "Στερεά Ελλάδα"},
    "peloponnese": {"en": "Peloponnese", "el": "Πελοπόννησος"},
    "western_macedonia": {"en": "Western Macedonia", "el": "Δυτική Μακεδονία"},
    "north_aegean": {"en": "North Aegean", "el": "Βόρειο Αιγαίο"},
    "south_aegean": {"en": "South Aegean", "el": "Νότιο Αιγαίο"},
    "ionian_islands": {"en": "Ionian Islands", "el": "Ιόνια Νησιά"},
}
UNKNOWN = "unknown"

# First two digits of a Greek postcode → region.
_POSTCODE: dict[str, str] = {}
for _r, _prefixes in {
    "attica": range(10, 20),  # Athens, Piraeus (18x), East/West Attica (19x)
    "peloponnese": [20, 21, 22, 23, 24],  # Corinthia, Argolida, Arcadia, Laconia, Messinia
    "western_greece": [25, 26, 27, 30],  # Achaia, Patras, Ilia, Aitoloakarnania
    "ionian_islands": [28, 29, 31, 49],  # Kefalonia, Zakynthos, Lefkada, Corfu
    "central_greece": [32, 33, 34, 35, 36],  # Viotia, Fokida, Evia, Fthiotida, Evrytania
    "thessaly": [37, 38, 40, 41, 42, 43],  # Magnesia, Volos, Larissa, Trikala, Karditsa
    "epirus": [44, 45, 46, 47, 48],  # Ioannina, Thesprotia, Arta, Preveza
    "western_macedonia": [50, 51, 52, 53],  # Kozani, Grevena, Kastoria, Florina
    "central_macedonia": [54, 55, 56, 57, 58, 59, 60, 61, 62, 63],  # Thessaloniki, Pella, Imathia, Pieria, Kilkis, Serres, Chalkidiki
    "eastern_macedonia_thrace": [64, 65, 66, 67, 68, 69],  # Kavala, Drama, Xanthi, Evros, Rhodope
    "crete": [70, 71, 72, 73, 74],  # Heraklion, Lasithi, Chania, Rethymno
    "north_aegean": [81, 82, 83],  # Lesvos, Lemnos, Chios, Samos
    "south_aegean": [84, 85],  # Cyclades, Dodecanese
}.items():
    for _p in _prefixes:
        _POSTCODE[f"{_p:02d}"] = _r
_POSTCODE["80"] = "attica"  # Kythira belongs to Attica's Islands unit

_GREEK_TO_LATIN = str.maketrans({
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "i", "θ": "th", "ι": "i", "κ": "k",
    "λ": "l", "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t",
    "υ": "y", "φ": "f", "χ": "ch", "ψ": "ps", "ω": "o",
})
_NOISE = {"greece", "hellas", "gr", "municipality", "of", "the", "city", "prefecture", "region", "district",
          "nomos", "dimos", "macedonia", "makedonia", "hospital", "general", "university"}
# A region name in the city field ("Heraklion, Crete", "Irakleio Attikis") is a strong signal on its own.
_REGION_WORDS = {"attica": "attica", "attiki": "attica", "attikis": "attica", "crete": "crete", "kriti": "crete",
                 "kritis": "crete", "krete": "crete", "lakonia": "peloponnese", "laconia": "peloponnese",
                 "chalkidiki": "central_macedonia", "halkidiki": "central_macedonia"}

# Single-word city names (after `normalize_city`). Generic words like "nea" or "agios" are never listed alone.
_CITY: dict[str, str] = {}
for _r, _names in {
    "attica": """athens athina athinai athen athene athenes athinon athnens piraeus pireas pireaus piraeous
        piraeurs peireous peiraias peiraeus marousi maroussi amarousio amaroussion chaidari haidari xaidari
        kifissia kifisia kallithea kalithea voula cholargos holargos faliro nikaia nikia elefsina eleusis
        peristeri glyfada glifada goudi filothei melissia papagou gerakas pallini vari vrilissia psychiko
        alimos argyroupoli ilioupoli ilipoli zografou zografos vyronas kaisariani dafni egaleo aigaleo ilion
        korydallos koridalos keratsini drapetsona perama salamina aspropyrgos megara acharnes menidi
        metamorfosi lykovrysi pefki chalandri halandri moschato tavros galatsi petroupoli petroupolis
        kamatero fyli markopoulo koropi paiania spata artemida rafina marathonas lavrio penteli vouliagmeni
        varkiza thrakomakedones ekali dionysos ampelokipoi ambelokipi kolonaki kypseli patisia pagrati
        pangrati exarchia exarcheia ilissia rizoupoli saronida anavyssos keratea
        pereus piraias peiraius peraeus kfisia vironas pikermi imitos petralona magoula""",
    "central_macedonia": """thessaloniki thessalonikis thessalonika salonica salonika saloniki efkarpia pylaia
        pilea kalamaria stavroupoli evosmos oraiokastro thermi panorama peraia sindos chortiatis exochi
        asvestochori serres katerini veria veroia naousa giannitsa edessa kilkis polygyros alexandreia
        kallikratia raidestos eksochi platamonas""",
    "thessaly": "larissa larrisa larisa larisis volos volou trikala karditsa mesourlo almyros tyrnavos elassona farsala kalambaka",
    "crete": """heraklion herakleion iraklion iraklio heraklio hraklion chania hania xania rethymno rethymnon
        ierapetra sitia voutes stavrakia""",
    "western_greece": """patras patra patrai rio rion agrinio grinion pyrgos pirgos aigio mesolongi mesologgion
        mesolongion amaliada nafpaktos naupaktos thermo krestena lechaina lexena kalavryta achaia""",
    "epirus": "ioannina loannina giannena arta preveza igoumenitsa",
    "eastern_macedonia_thrace": """alexandroupoli alexandroupolis alexandroupolos aleksandroupoli komotini xanthi
        kavala drama orestiada didymoteicho didimoteicho chrisoupoli chrysoupoli xsanthi""",
    "central_greece": "lamia chalcis chalkida chalikida halkida xalkida livadeia livadia thiva thebes amfissa karpenisi",
    "peloponnese": "kalamata tripoli tripolis sparti sparta corinth korinthos argos nafplio nafplion kiato",
    "western_macedonia": "kozani ptolemaida florina kastoria grevena",
    "north_aegean": "chios mytilene mitilini mytilini lesvos lesbos samos limnos myrina",
    "south_aegean": "rhodes rodos rhodos syros ermoupoli kos naxos paros santorini thira kalymnos mykonos",
    "ionian_islands": "corfu kerkyra kerkira zakynthos zante argostoli kefalonia lefkada ithaki ithaca",
}.items():
    for _n in _names.split():
        _CITY.setdefault(_n, _r)

# Multi-word names, checked before single words.
_CITY_PHRASES: dict[str, str] = {
    "nea kifissia": "attica", "n makri": "attica", "n smirni": "attica", "nea liosia": "attica",
    "ag nikolaos": "crete", "nea ionia": "attica", "neo faliro": "attica", "paleo faliro": "attica",
    "palaio faliro": "attica", "agia paraskevi": "attica", "ag paraskevi": "attica", "ag paraskeui": "attica",
    "nea smyrni": "attica", "nea smirni": "attica", "agios dimitrios": "attica", "agioi anargyroi": "attica",
    "ano liosia": "attica", "neo psychiko": "attica", "agia varvara": "attica", "nea filadelfeia": "attica",
    "nea erythraia": "attica", "nea penteli": "attica", "nea makri": "attica", "nea chalkidona": "attica",
    "ag eleutherios": "attica", "agios eleftherios": "attica", "n herakeleios": "attica", "nea irakleio": "attica",
    "nea efkarpia": "central_macedonia", "nea moudania": "central_macedonia", "nea raidestos": "central_macedonia",
    "agios nikolaos": "crete", "rio patras": "western_greece", "agioi apostoloi": "attica",
}
# Prefixes catch truncations and typos ("Alexandroup", "Thessalonik").
_CITY_PREFIXES: list[tuple[str, str]] = [
    ("thessalon", "central_macedonia"), ("thesalon", "central_macedonia"), ("alexsandroup", "eastern_macedonia_thrace"), ("alexandroup", "eastern_macedonia_thrace"),
    ("aleksandroup", "eastern_macedonia_thrace"), ("herak", "crete"), ("irakl", "crete"), ("ioannin", "epirus"),
    ("athin", "attica"), ("athen", "attica"), ("pirae", "attica"), ("peirae", "attica"), ("patra", "western_greece"),
    ("laris", "thessaly"),
]


def normalize_city(city: str) -> str:
    text = unicodedata.normalize("NFKD", city)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = text.translate(_GREEK_TO_LATIN)  # also fixes mixed-script strings like "Νikaia"
    tokens = [t for t in re.sub(r"[^a-z]+", " ", text).split() if t not in _NOISE]
    return " ".join(tokens)


def region_from_postcode(postcode: str | None) -> str | None:
    if not postcode:
        return None
    compact = re.sub(r"[\s-]", "", postcode)  # "124 61", "41 110", "GR-12461"
    m = re.search(r"(?<!\d)\d{5}(?!\d)", compact)
    return _POSTCODE.get(m.group(0)[:2]) if m else None


def region_from_city(city: str | None) -> str | None:
    if not city:
        return None
    norm = normalize_city(city)
    if not norm:
        return None
    tokens = norm.split()
    for token in tokens:  # a region named in the city field wins: "Irakleio Attikis" is in Attica, not Crete
        if token in _REGION_WORDS:
            return _REGION_WORDS[token]
    for phrase, region in _CITY_PHRASES.items():
        if f" {phrase} " in f" {norm} ":
            return region
    for token in tokens:
        if token in _CITY:
            return _CITY[token]
    for token in tokens:
        for prefix, region in _CITY_PREFIXES:
            if token.startswith(prefix):
                return region
    return None


def site_regions(postcode: str | None, city: str | None) -> list[str]:
    """Postcode first, then city. If both resolve but disagree (a data error in one of them), keep both:
    the site then matches either region filter, which is the fail-open choice."""
    by_pc, by_city = region_from_postcode(postcode), region_from_city(city)
    regions = [r for r in (by_pc, by_city) if r]
    return list(dict.fromkeys(regions)) or [UNKNOWN]
