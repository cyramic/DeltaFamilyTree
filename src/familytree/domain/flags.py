from dataclasses import dataclass
from pathlib import Path

FLAGS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "flags"

@dataclass(frozen=True)
class Flag:
    kind: str  # "image" | "emoji" | "none"
    value: str  # file path for "image", emoji string for "emoji"
    label: str = ""

def _img(rel_path: str, label: str) -> Flag:
    full_path = (FLAGS_DIR / rel_path).resolve()
    return Flag(kind="image", value=str(full_path), label=label)

def _emoji(symbol: str, label: str) -> Flag:
    return Flag(kind="emoji", value=symbol, label=label)

def get_location_flag(birth_place: str | None) -> Flag:
    if not birth_place:
        return Flag(kind="none", value="")
    bp = birth_place.lower()

    # Match common regions/countries to ISO 3166-1 alpha-2 codes
    code = None
    if any(k in bp for k in ["wales", "cymru"]):
        return _emoji("🏴󠁧󠁢󠁷󠁬󠁳󠁿", "Wales")
    if any(k in bp for k in ["scotland"]):
        return _emoji("🏴󠁧󠁢󠁳󠁣󠁴󠁿", "Scotland")
    elif any(k in bp for k in ["northern ireland"]):
        return "🏴"  # Northern Ireland
    if any(
            k in bp
            for k in [
                "england"
            ]
    ):
        return _emoji("🏴󠁧󠁢󠁥󠁮󠁧󠁿", "England")

    if any(k in bp for k in ["uk", "united kingdom", "britain", "great britain"]):
        return _emoji("🇬🇧", "United Kingdom")
    if any(k in bp for k in ["usa", "united states", "america", "u.s."]):
        return _emoji("🇺🇸", "United States")
    iso_map = {
        "ireland": ("IE", "Ireland"),
        "canada": ("CA", "Canada"),
        "australia": ("AU", "Australia"),
        "france": ("FR", "France"),
        "germany": ("DE", "Germany"),
        "italy": ("IT", "Italy"),
        "switzerland": ("CH", "Switzerland"),
        "netherlands": ("NL", "Netherlands"),
        "belgium": ("BE", "Belgium"),
    }
    for key, (code, label) in iso_map.items():
        if key in bp:
            emoji = "".join(chr(127397 + ord(c)) for c in code)
            return _emoji(emoji, label)
    if "native" in bp:
        return _emoji("🟡", "Indigenous / Native")

    if any(k in bp for k in ["nibolia"]):
        return _img("fictional/nibolia.png", "Nibolia")
    if any(k in bp for k in ["nibon"]):
        return _img("fictional/nibon.png", "Nibon")
    if any(k in bp for k in ["republic of licks"]):
        return _img("fictional/licks.png", "Republic of Licks")

    return Flag(kind="none", value="")
