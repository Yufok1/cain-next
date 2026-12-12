"""Small sourced D2R catalog, compiled into the Ask context."""
from functools import cache
from collections import deque
import re
import json
from pathlib import Path

# Paths are named area connections, not coordinates inside a generated map.
ROUTES = (
    ("Act I", "Rogue Encampment > Blood Moor > Cold Plains > Stony Field > Underground Passage > Dark Wood"),
    ("Act I", "Dark Wood > Black Marsh > Tamoe Highland > Monastery Gate > Outer Cloister > Barracks > Jail > Inner Cloister > Cathedral > Catacombs"),
    ("Act I", "Black Marsh > Forgotten Tower > Tower Cellar; Catacombs waypoint on level 2, Andariel on level 4"),
    ("Act II", "Lut Gholein > Rocky Waste > Dry Hills > Halls of the Dead; Cube chest on level 3"),
    ("Act II", "Dry Hills > Far Oasis > Maggot Lair; Staff of Kings on level 3"),
    ("Act II", "Far Oasis > Lost City > Valley of Snakes > Claw Viper Temple; Amulet of the Viper on level 2"),
    ("Act II", "Palace Cellar > Arcane Sanctuary > Canyon of the Magi > the marked Tal Rasha tomb"),
    ("Act III", "Kurast Docks > Spider Forest > Flayer Jungle > Lower Kurast > Kurast Bazaar > Upper Kurast > Kurast Causeway > Travincal"),
    ("Act III", "Travincal > Durance of Hate; waypoint on level 2, Mephisto on level 3"),
    ("Act IV", "Pandemonium Fortress > Outer Steppes > Plains of Despair > City of the Damned > River of Flame > Chaos Sanctuary"),
    ("Act V", "Harrogath > Bloody Foothills > Frigid Highlands > Arreat Plateau > Crystalline Passage"),
    ("Act V", "Crystalline Passage > Glacial Trail > Frozen Tundra > Ancients' Way > Arreat Summit > Worldstone Keep > Throne of Destruction"),
)

ORIGINAL = "https://classic.battle.net/diablo2exp/items/runewords-original.shtml"
EXPANSION = "https://classic.battle.net/diablo2exp/items/runewords-110.shtml"
PATCH_24 = "https://news.blizzard.com/en-us/article/23788293/diablo-ii-resurrected-patch-2-4-ladder-now-live"
RECIPES = {
    "Ancient's Pledge": ("shield", ("Ral", "Ort", "Tal"), ORIGINAL),
    "Stealth": ("body armor", ("Tal", "Eth"), ORIGINAL),
    "Leaf": ("staff", ("Tir", "Ral"), ORIGINAL),
    "Steel": ("sword, axe or mace", ("Tir", "El"), ORIGINAL),
    "Lore": ("helm", ("Ort", "Sol"), ORIGINAL),
    "Rhyme": ("shield", ("Shael", "Eth"), ORIGINAL),
    "Smoke": ("body armor", ("Nef", "Lum"), ORIGINAL),
    "Spirit": ("sword or shield", ("Tal", "Thul", "Ort", "Amn"), EXPANSION),
    "Insight": ("polearm or staff, also bow or crossbow in D2R since patch 2.4",
                ("Ral", "Tir", "Tal", "Sol"), f"{EXPANSION} and {PATCH_24}"),
    "Treachery": ("body armor", ("Shael", "Thul", "Lem"),
                  "https://classic.battle.net/diablo2exp/items/runewords-111.shtml"),
}


@cache
def legacy_recipes():
    path = Path(__file__).with_name("runewords.json")
    return json.loads(path.read_text(encoding="utf-8"))["recipes"] if path.exists() else []


@cache
def recipe_names():
    return set(RECIPES).union(row["name"] for row in legacy_recipes())


@cache
def catalog_context():
    lines = ["D2R ROUTES. Base campaign area links, no claim about visible directions. Forest routes may branch.",
             "Act V only in expansion eras. Source: https://classic.battle.net/diablo2exp/maps/"]
    lines += [f"{act}: {route}" for act, route in ROUTES]
    lines.append("RUNES. D2R expansion baseline. For irreversible advice verify the exact eligible subtype, "
                 "the mode and the item on screen. Countess is an early rune farm; "
                 "Qual-Kehk's Act V rescue reward is Ral, Ort and Tal. "
                 "Source: https://classic.battle.net/diablo2exp/items/runes.shtml")
    groups = {}
    def add_recipe(name, base, runes, source, era):
        groups.setdefault((source, era), []).append(f"{name}: {base} | {len(runes)} | {' then '.join(runes)}")

    for name, (base, runes, source) in RECIPES.items():
        add_recipe(name, base, runes, source, "D2R expansion baseline; verify mode and exact base.")
    for row in legacy_recipes():
        if row["name"] not in RECIPES:
            add_recipe(row["name"], row["base"], row["runes"], row["source"], row["era"])
    lines.append("Runewords: nonmagical base | exact socket count | insertion order.")
    for (source, era), rows in groups.items():
        lines.append(f"{era} Source: {source}")
        lines.extend(rows)
    return "\n".join(lines)


def is_web_question(text):
    # Explicit lookup wording can cover any topic.
    return bool(re.search(r"\b(look (?:it |that )?up|search (?:the )?(?:web|internet)|(?:check|search|look) online|google|search for|research (?:how|why|what|whether|when|where|the|this))\b",
                          text, re.I) or re.match(r"^(?:cain[, ]+)?(?:(?:could|can) you )?(?:please )?research\b", text.strip(), re.I) or re.search(
        r"\b(this (?:ladder )?season|latest (?:diablo |d2r )?patch|"
        r"worth trad(?:ing|e)|trade value|price check|what(?:'s| is) (?:this|it) worth)\b", text, re.I))


def is_read_question(text):
    return bool(re.fullmatch(r"(?:cain[, ]+)?(?:(?:can|could) you )?(?:please )?read "
                             r"(?:this|that|the (?:tooltip|quest|text|dialogue|screen))"
                             r"(?: to me| aloud)?[.!?]*", text.strip(), re.I))


def refers_to_screen(text):
    return bool(re.search(r"\b(this|that|it|here|these|those|pointing|hovering)\b", text, re.I))


def requires_current_image(text):
    return is_visible_item_question(text) or bool(re.search(
        r"\b(?:(?:this|that|these|those) (?:items?|stats?|tooltips?|gear|weapons?|armou?r|"
        r"shields?|rings?|amulets?|boots|gloves|helms?|screen)|"
        r"what does (?:this|that) mean|"
        r"what (?:stats|mods|affixes) does (?:it|this|that) have|"
        r"what(?:'s| is) (?:this|that|it) worth|"
        r"should i (?:equip|wear) (?:this|that|it)|"
        r"which (?:one|item) (?:should|would|do) (?:i|you) (?:equip|use|wear)|"
        r"what (?:am i|i'm) (?:pointing at|hovering over))\b", text, re.I)
        or re.fullmatch(r"\s*what(?:'s| is) (?:this|that)[.!?]*\s*", text, re.I))


def is_visible_item_question(text):
    """Recognize questions answerable from the visible tooltip and player context."""
    return bool(re.fullmatch(
        r"(?:cain[, ]+)?(?:"
        r"what (?:stats|mods|affixes) does (?:this|that|it|this item|that item|the item) have|"
        r"what(?:'s| is) (?:this|that)(?: item)?(?: mean)?|"
        r"what does (?:this|that)(?: item)? (?:mean|do)|"
        r"what are (?:the )?stats (?:on|for) (?:this|that)(?: item)?|"
        r"which (?:one|item) should i (?:equip|use|wear)|"
        r"should i (?:equip|wear) (?:this|that|it)|"
        r"is (?:this|that|it) (?:better|an upgrade)"
        r")[.!?]*", text.strip(), re.I))


def needs_previous_frame(text):
    return bool(re.search(r"\b(compar\w*|better|worse|upgrade|tradeoff|swap|switch|versus|vs|"
                          r"difference|changed|before|earlier|previous|last (?:one|item|screen)|"
                          r"which (?:one|item)|(?:what|how) about (?:this|that)|other one|instead)\b", text, re.I))


def is_game_question(text):
    return bool(re.search(r"\b(diablo|d2r?|rune\w*|mercenary|paladin|sorceress|necromancer|"
                          r"barbarian|assassin|druid|amazon|ladder|horadric|cube|quest|"
                          r"socket\w*|runeword\w*|resistan\w*|farming|loot|build|"
                          r"andariel|duriel|mephisto|baal|countess|act [1-5ivx]+)\b", text, re.I))


def game_goal(text):
    match = re.fullmatch(r"(?:cain[, ]+)?(?:remember|save) (?:that )?my (?:diablo |game )?goal (?:is|:)\s*(.+)",
                         text.strip(), re.I)
    return match[1].strip()[:280] if match else ""


@cache
def area_graph(classic):
    edges, names = {}, {}
    for act, route in ROUTES:
        if classic and act == "Act V":
            continue
        areas = route.split(";", 1)[0].split(" > ")
        for name in areas:
            names[name.casefold()] = name
        for origin, destination in zip(areas, areas[1:]):
            # Treat these as directed campaign links. Quest gates and return
            # routes vary, so don't invent a reverse connection.
            edges.setdefault(origin, []).append(destination)
    return edges, names


def explicit_route(question, profile):
    """Answer a named route locally when every link is in the catalog."""
    match = re.fullmatch(r"(?:cain[, ]+)?(?:how do i (?:get|go)|take me|show me the way) "
                         r"from (?:the )?(.+?) to (?:the )?(.+?)[.!?]*", question.strip(), re.I)
    if not match:
        return None
    links, names = area_graph(bool(re.search(r"\b(?:d2 )?classic\b", profile, re.I)))
    start, goal = (names.get(part.strip().casefold()) for part in match.groups())
    if not start or not goal or start == goal:
        return None
    pending = deque([(start, None)])
    seen = {start}
    while pending:
        area, first = pending.popleft()
        for destination in links.get(area, ()):
            if destination == goal:
                return f"From {start}, head to {first or destination} first."
            if destination not in seen:
                seen.add(destination)
                pending.append((destination, first or destination))
    return None
