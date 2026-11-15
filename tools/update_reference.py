"""Rebuild recipe facts from public Blizzard pages, without installed game data."""
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
from urllib.request import urlopen

SOURCES = ["https://classic.battle.net/diablo2exp/items/runewords-" + page + ".shtml"
           for page in ("original", "110", "111")]
RUNES = set("El Eld Tir Nef Eth Ith Tal Ral Ort Thul Amn Sol Shael Dol Hel Io Lum Ko Fal Lem Pul Um Mal Ist Gul Vex Ohm Lo Sur Ber Jah Cham Zod".split())


def plain(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def recipes(html, source):
    rows = re.findall(r"<tr\b[^>]*>((?:(?!<tr\b).)*?)</tr>", html, re.I | re.S)
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
        if len(cells) != 4:
            continue
        name, allowed, order = [plain(cell) for cell in cells[:3]]
        base = re.match(r"([2-6]) Socket (.+)", allowed)
        runes = [rune.strip() for rune in order.split("+")]
        if base and len(runes) == int(base[1]) and set(runes) <= RUNES:
            yield {"name": re.sub(r"\s*\([^)]*\)", "", name).strip(" *"),
                   "sockets": int(base[1]), "base": base[2], "runes": runes,
                   "era": "Legacy LoD recipe. Verify current D2R mode availability and subtype rules.",
                   "source": source}


def main():
    records = []
    for source in SOURCES:
        with urlopen(source, timeout=30) as response:
            records.extend(recipes(response.read().decode("utf-8", errors="replace"), source))
    by_name = {row["name"]: row for row in records}
    if len(by_name) < 75 or by_name.get("Spirit", {}).get("runes") != ["Tal", "Thul", "Ort", "Amn"]:
        raise RuntimeError("Public table structure changed. Existing catalog retained.")
    target = Path(__file__).resolve().parents[1] / "cain" / "runewords.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"retrieved_utc": datetime.now(timezone.utc).isoformat(),
                                     "recipes": list(by_name.values())}, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    print(f"Saved {len(by_name)} sourced rune recipes.")


if __name__ == "__main__":
    main()
