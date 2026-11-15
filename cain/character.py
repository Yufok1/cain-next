"""Only explicit player statements become saved character facts."""
import json
import re

CHOICES = {
    "class": ("Amazon", "Assassin", "Barbarian", "Druid", "Necromancer", "Paladin", "Sorceress", "Warlock"),
    "difficulty": ("Normal", "Nightmare", "Hell"),
    "mode": ("Offline", "Online Ladder", "Online Non-Ladder"),
    "edition": ("Classic", "LoD", "Reign of the Warlock"),
    "death_mode": ("Softcore", "Hardcore"),
}


def validate_character(value):
    if not isinstance(value, dict):
        return {}
    clean = {key: value[key] for key, choices in CHOICES.items() if value.get(key) in choices}
    if type(value.get("level")) is int and 1 <= value["level"] <= 99:
        clean["level"] = value["level"]
    for key in ("build", "goal"):
        if isinstance(value.get(key), str):
            clean[key] = value[key].strip()[:280]
    return clean


def character_update(text):
    text = re.sub(r"^cain[, ]+", "", text.strip(), flags=re.I)
    if re.fullmatch(r"(?:forget|clear|reset) my (?:character|game profile)[.!?]*", text, re.I):
        return {"clear": True}
    match = re.fullmatch(r"(?:remember|save|update|set) my (?:diablo |game )?"
                         r"(character|class|level|difficulty|mode|edition|build|goal) (?:is |to )?(.+?)[.!]*", text, re.I)
    if not match:
        return None
    field, statement = match[1].lower(), match[2]
    if re.search(r"\b(not|maybe|might|perhaps|if)\b", statement, re.I) or statement.endswith("?"):
        return None
    if field in ("build", "goal"):
        return {field: statement[:280]}
    result = {}
    for key, choices in CHOICES.items():
        for choice in choices:
            if re.search(r"\b" + re.escape(choice) + r"\b", statement, re.I):
                result[key] = choice
    if re.search(r"\bnon[- ]?ladder\b", statement, re.I):
        result["mode"] = "Online Non-Ladder"
    elif re.search(r"\bladder\b", statement, re.I):
        result["mode"] = "Online Ladder"
    elif re.search(r"\b(?:offline|single player)\b", statement, re.I):
        result["mode"] = "Offline"
    level = re.search(r"\blevel\s+(\d{1,2})\b", statement, re.I)
    if field == "level":
        level = re.fullmatch(r"(?:level )?(\d{1,2})", statement, re.I)
    if level:
        result["level"] = int(level[1])
    if field != "character":
        result = {field: result[field]} if field in result else {}
    return validate_character(result) or None


def character_context(preferences):
    facts = validate_character(preferences.character)
    return preferences.game_profile + ("\nPlayer-confirmed character facts: " + json.dumps(facts) if facts else "")
