#!/usr/bin/env python3
"""Add the Brawler class and the shared Marchutan board to the Daevanion board planner.

Usage:
    python3 tools/daevanion/build_boards.py            # rebuild from data/daevanion/
    python3 tools/daevanion/build_boards.py --fetch    # re-download boards from NCSOFT first

Inputs (data/daevanion/):
    api/board_91..94.json   Brawler's Nezekan/Zikel/Vaizel/Triniel boards (Global), from
                            NCSOFT's character API (the backend of aion2.plaync.com)
    api/board_97.json       Marchutan (Global); identical for every class
    brawler-build.json      node ids per board for the Brawler build (read from screenshots)
    marchutan-build.json    node ids for the Marchutan build
    brawler-skills.json     Brawler skill ids and names (Aion2Data)
    icons/                  Brawler skill icons and class emblem (Aion2Data)

Output: src/tools/daevanion-boards.html, between the BEGIN/END generated markers.
The planner's own code changes for these tabs (tab buttons, Marchutan cases) are
hand-made in that file; this script only writes the data and text blocks.
"""

import argparse
import base64
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import route  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT, "data", "daevanion")
PLANNER = os.path.join(ROOT, "src", "tools", "daevanion-boards.html")
MARK = {
    "data": ("/* BEGIN generated: Brawler + Marchutan data (tools/daevanion/build_boards.py) */",
             "/* END generated data */"),
    "text": ("/* BEGIN generated: Brawler + Marchutan text (tools/daevanion/build_boards.py) */",
             "/* END generated text */"),
}

GRADE = {"None": 0, "Common": 1, "Rare": 2, "Legend": 3, "Unique": 4}
TYPE = {"Start": 0, "Stat": 1, "SkillLevel": 2}
BRAWLER_BOARDS = [(91, "Nezekan", 12), (92, "Zikel", 20), (93, "Vaizel", 30), (94, "Triniel", 40)]
MARCHUTAN_BOARD = 97

# Stats Marchutan adds that the planner doesn't have yet: key, name, is %, divisor.
NEW_STATS = {
    "Weapon Damage Boost": ("WeaponAmplifyDamage", "Weapon Damage Boost", True, 100),
    "Weapon Damage Tolerance": ("WeaponDecreaseDamage", "Weapon Damage Tolerance", True, 100),
    "Endurance": ("Endurance", "Endurance", True, 100),
    "Endurance Penetration": ("EndurancePenetration", "Endurance Penetration", True, 100),
    "Restoration": ("Restoration", "Restoration", True, 100),
    "Restoration Penetration": ("RestorationPenetration", "Restoration Penetration", True, 100),
    "HP increase": ("HPMaxRate", "Max HP Increase", True, 100),
    "Accuracy Bonus": ("Accuracy", "Accuracy", False, 1),
    "Block": ("Block", "Block", False, 1),
}
# Short labels the planner draws on Marchutan's new stat nodes.
ABBREV = {"WeaponAmplifyDamage": "W.DMG", "WeaponDecreaseDamage": "W.TOL", "Endurance": "END",
          "EndurancePenetration": "E.PEN", "Restoration": "RES", "RestorationPenetration": "R.PEN",
          "HPMaxRate": "HP%", "Accuracy": "ACC", "Block": "BLK"}
# Effect text in NCSOFT's API -> planner stat name, where the two differ.
EFFECT_NAMES = {"Attack Bonus": "Attack", "Defense Bonus": "Defense", "HP": "Max HP", "MP": "Max MP"}

# Brawler route: orange core nodes -> active skills -> passives -> remaining stats.
BRAWLER_CORES = ["Combat Speed", "Cooldown Reduction", "Damage Boost", "Critical Damage Boost",
                 "Multi-Hit Chance", "Damage Tolerance"]
BRAWLER_ACTIVES = ["Exploding Fist", "Rampage", "Roundhouse", "Ascending Blow", "Chain Fist", "Ground Smash",
                   "Sweeping Kick", "Flurry", "Typhoon Flurry", "Whirlwind", "Shoulder Tackle", "Defiance"]
BRAWLER_PASSIVES = ["Dominance", "Rampage Boost", "Impact Hit", "Massive Rage", "Shatter Frontline", "Lightweight",
                    "Mental Conversion", "Revitalization Contract", "Hold the Line", "Impact Blow"]
BRAWLER_FILL = ["Attack", "Critical Hit", "Max HP", "Defense", "Critical Hit Resist", "Max MP"]
# Marchutan route: orange -> blue -> green -> grey commons (damage first).
MARCHUTAN_FILL = ["Attack", "Critical Hit", "Accuracy", "Max HP", "Defense", "Block", "Critical Hit Resist"]

TEXT = {
    "titles": {"brawler": "Brawler", "marchutan": "Marchutan · Shared"},
    "description": {
        "brawler": "Front-line melee damage: Exploding Fist, Rampage, Roundhouse and Ascending Blow, "
                   "with Dominance and Rampage Boost as the key passives.",
        "marchutan": "All four Weapon Damage Boost corners first, then the blue and green nodes along the way. "
                     "A 90-point build; the full board is 232.",
    },
    "core": {
        "brawler": ["Exploding Fist", "Rampage", "Roundhouse", "Ascending Blow", "Chain Fist", "Ground Smash",
                    "Sweeping Kick", "Flurry", "Whirlwind", "Shoulder Tackle", "Dominance", "Rampage Boost",
                    "Impact Hit", "Massive Rage", "Shatter Frontline", "Lightweight"],
        "marchutan": [],
    },
    "explain": {
        "brawler": [
            ["Orange core nodes first", "Combat Speed → Cooldown Reduction → Damage Boost → Critical Damage Boost → "
             "Multi-Hit Chance, then Damage Tolerance. All 13 are done at 201 points."],
            ["Then the active skills", "Exploding Fist → Rampage → Roundhouse → Ascending Blow → Chain Fist → "
             "Ground Smash → Sweeping Kick → Flurry → Typhoon Flurry → Whirlwind → Shoulder Tackle → Defiance; "
             "done at 349."],
            ["Then the passives", "Dominance → Rampage Boost → Impact Hit → Massive Rage → Shatter Frontline → "
             "Lightweight → Mental Conversion → Revitalization Contract → Hold the Line → Impact Blow; done at 387."],
            ["Stats last", "Attack, Critical Hit, Max HP, Defense, Critical Hit Resist and Max MP fill the rest, "
             "to all 416 points."],
        ],
        "marchutan": [
            ["Weapon Damage Boost first", "All four orange Weapon Damage Boost corners, one at a time; done at 71 "
             "points, as most of this build is the paths out to them."],
            ["Blue and green on the way", "Endurance and Restoration Penetration (blue) and nine green paired-stat "
             "nodes sit along those paths; all taken by 81."],
            ["Commons last", "Attack, Critical Hit, Accuracy, Max HP, Defense, Block, then Critical Hit Resist, "
             "to 90 points."],
        ],
    },
    "newClassSummaries": {
        "brawler": "This route follows <a href=\"https://questlog.gg/aion-2/en/character-builder/"
                   "NemesisOfTheThunderousMoonlight?build-id=118261\" target=\"_blank\" rel=\"noopener\">a "
                   "questlog.gg Brawler build</a> (415 points), plus one Critical Hit node on Zikel (row 4, "
                   "column 7) for the last point. Typhoon Flurry (+1) and Defiance (+2) are partial; the minor "
                   "passives come in where the build includes them.",
    },
}


def fetch_boards():
    """Re-download the boards from NCSOFT's character API (any public character works)."""
    search = ("https://api-search.plaync.com/aion2global/search/v2/character?"
              + urllib.parse.urlencode({"keyword": "dynasty", "region": "nae", "localeInfo": "en-US"}))
    get = lambda url: json.load(urllib.request.urlopen(  # noqa: E731
        urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60))
    char = next(c for c in get(search)["list"] if c["level"] == 45)
    for board_id, *_ in BRAWLER_BOARDS + [(MARCHUTAN_BOARD,)]:
        url = ("https://aion2.plaync.com/api/character/daevanion/detail?" + urllib.parse.urlencode(
            {"lang": "en-US", "region": "nae", "characterId": urllib.parse.unquote(char["characterId"]),
             "serverId": char["serverId"], "boardId": board_id}))
        nodes = get(url)["nodeList"]
        with open(os.path.join(DATA_DIR, "api", f"board_{board_id}.json"), "w") as f:
            json.dump({"nodeList": nodes}, f, indent=1, ensure_ascii=False)
        print(f"fetched board {board_id}: {sum(n['type'] != 'None' for n in nodes)} nodes", file=sys.stderr)


def load(name):
    with open(os.path.join(DATA_DIR, name)) as f:
        return json.load(f)


def data_uri(path):
    with open(path, "rb") as f:
        return "data:image/webp;base64," + base64.b64encode(f.read()).decode()


def convert(board_id, stats, skill_ids):
    """NCSOFT API board -> planner node lists, adding any new stat keys to `stats`."""
    by_name = {v["name"]: k for k, v in stats.items()}
    nodes = []
    for n in load(f"api/board_{board_id}.json")["nodeList"]:
        if n["type"] == "None":
            continue
        effects = []
        for e in n["effectList"]:
            if not e["desc"].strip():  # the centre node has a blank effect
                continue
            m = re.fullmatch(r"(.+?) \+([\d.]+)%?", e["desc"])
            if not m:
                raise SystemExit(f"board {board_id}: can't read effect {e['desc']!r}")
            label, value = m.group(1), float(m.group(2))
            if n["type"] == "SkillLevel":
                if label not in skill_ids:
                    raise SystemExit(f"board {board_id}: unknown skill {label!r}")
                effects.append([int(skill_ids[label]), 1])
                continue
            label = EFFECT_NAMES.get(label, label)
            if label not in by_name and label in NEW_STATS:
                key, name, pct, div = NEW_STATS[label]
                stats[key] = {"name": name, "pct": pct, "div": div}
                by_name[name] = by_name[label] = key
            key = by_name.get(label)
            if key is None:
                raise SystemExit(f"board {board_id}: no stat key for {label!r}; add it to NEW_STATS")
            effects.append([key, round(value * stats[key]["div"])])
        cost = GRADE[n["grade"]]
        nodes.append([n["nodeId"], n["row"], n["col"], cost, TYPE[n["type"]], cost, effects])
    return nodes


def label(node, stats, skills):
    if not node[6]:
        return None
    k = str(node[6][0][0])
    return skills[k]["name"] if node[4] == 2 else stats[k]["name"]


def brawler(planner_data):
    ranger = planner_data["ranger"]
    stats = {k: dict(v) for c in planner_data.values() for k, v in c["stats"].items()}
    names = load("brawler-skills.json")
    skill_ids = {v["name"]: k for k, v in names.items()}
    skills = {k: {"name": v["name"], "slug": f"{k}-{re.sub(r'[^a-z0-9]+', '-', v['name'].lower()).strip('-')}",
                  "icon": data_uri(os.path.join(DATA_DIR, "icons", f"{k}.webp"))} for k, v in names.items()}
    build = load("brawler-build.json")
    boards = []
    for order, (board_id, name, level) in enumerate(BRAWLER_BOARDS, 1):
        nodes = convert(board_id, stats, skill_ids)
        boards.append({"id": board_id, "classId": "Brawler", "order": order, "name": name, "level": level,
                       "pointType": "DaevanionCrystal", "desc": ranger["boards"][order - 1]["desc"],
                       "totalCost": sum(n[5] for n in nodes), "nodes": nodes, "selected": sorted(build[name])})
    lab = lambda n: label(n, stats, skills)  # noqa: E731
    stages = ([(s, (lambda s: lambda n: n[3] == 4 and lab(n) == s)(s)) for s in BRAWLER_CORES]
              + [(s, (lambda s: lambda n: lab(n) == s)(s)) for s in BRAWLER_ACTIVES + BRAWLER_PASSIVES + BRAWLER_FILL])
    sequence, milestones = route.solve([b["nodes"] for b in boards], [set(b["selected"]) for b in boards], stages)
    used = {str(e[0]) for b in boards for n in b["nodes"] for e in n[6] if n[4] != 2}
    keep = used | {"CombatSpeed", "CoolTimeDecrease", "AmplifyAllDamage", "AmplifyCriticalDamage",
                   "AdditionalHitRate", "FixingDamage", "Critical", "HPMax", "MPMax", "Defense", "CriticalResist"}
    return {
        "classSlug": "brawler", "boards": boards,
        "stats": {k: v for k, v in stats.items() if k in keep}, "skills": skills,
        "sequence": sequence, "priorities": [[s] for s, _ in stages],
        "milestones": [dict(m, optional=False) for m in milestones],
        "optimization": {"method": "Fixed community build. Stages in order: orange cores, active skills, passives, "
                                   "then stats; each stage connected to owned nodes at minimum cost "
                                   "(exact Steiner tree per board), targets reached one at a time. "
                                   "Connected-board model."},
    }


def marchutan(planner_data):
    stats = {k: dict(v) for c in planner_data.values() for k, v in c["stats"].items()}
    nodes = convert(MARCHUTAN_BOARD, stats, {})
    build = set(load("marchutan-build.json"))
    lab = lambda n: stats[str(n[6][0][0])]["name"] if n[6] else None  # noqa: E731
    stages = [("Weapon Damage Boost ×4", lambda n: n[3] == 4),
              ("Blue nodes", lambda n: n[3] == 3),
              ("Green nodes", lambda n: n[3] == 2)]
    stages += [(s, (lambda s: lambda n: n[3] == 1 and lab(n) == s)(s)) for s in MARCHUTAN_FILL]
    sequence, milestones = route.solve([nodes], [build], stages)
    board = {"id": MARCHUTAN_BOARD, "classId": "Shared", "order": 7, "name": "Marchutan", "level": 45,
             "pointType": "Season02Crystal01",
             "desc": "Daevanion Board imbued with the power of the Empyrean Lord, Marchutan.\n"
                     "Core Nodes: Weapon Damage Boost, Weapon Damage Tolerance\nBoard Starting Level: 45",
             "totalCost": sum(n[5] for n in nodes), "nodes": nodes, "selected": sorted(build)}
    used = {str(e[0]) for n in nodes for e in n[6]}
    shown = [m for m in milestones if m["name"] in ("Weapon Damage Boost ×4", "Blue nodes", "Green nodes")]
    return {
        "classSlug": "marchutan", "boards": [board],
        "stats": {k: v for k, v in stats.items() if k in used | {"HPMax", "MPMax"}}, "skills": {},
        "sequence": sequence, "budget": sequence[-1]["cumulative"],
        "milestones": [m["points"] for m in shown],
        "milestoneLabels": [m["name"] for m in shown] + ["Full build"],
        "optimization": {"method": "Fixed community build. Orange, then blue, then green, then commons; each "
                                   "stage connected at minimum cost (exact Steiner tree), targets one at a time."},
    }


def js_assign(obj_name, values):
    return "".join(f"{obj_name}.{k}={json.dumps(v, ensure_ascii=False)};\n" for k, v in values.items())


def replace_block(html, which, body):
    begin, end = MARK[which]
    if begin in html:
        return re.sub(re.escape(begin) + r".*?" + re.escape(end), lambda _: f"{begin}\n{body}{end}", html, flags=re.S)
    anchor = {"data": re.search(r"const DATA=\{.*?\};\n", html, re.S), "text": re.search(r"function name\(d,n\)", html)}[which]
    if anchor is None:
        raise SystemExit(f"can't find where to insert the {which} block")
    at = anchor.end() if which == "data" else anchor.start()
    return html[:at] + f"{begin}\n{body}{end}\n" + html[at:]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help="re-download the boards from NCSOFT's API first")
    args = ap.parse_args()
    if args.fetch:
        fetch_boards()
    with open(PLANNER, encoding="utf-8") as f:
        html = f.read()
    planner_data = json.loads(re.search(r"const DATA=(\{.*?\});\n", html, re.S).group(1))
    data = {"brawler": brawler(planner_data), "marchutan": marchutan(planner_data)}
    html = replace_block(html, "data", f"Object.assign(DATA,{json.dumps(data, ensure_ascii=False, separators=(',', ':'))});\n")
    text = "".join(js_assign(name, values) for name, values in TEXT.items())
    text += f"Object.assign(abbrev,{json.dumps(ABBREV)});\n"  # short labels drawn on the board
    html = replace_block(html, "text", text)
    with open(PLANNER, "w", encoding="utf-8") as f:
        f.write(html)
    for cls, d in data.items():
        print(f"{cls}: {len(d['sequence'])} purchases, {d['sequence'][-1]['cumulative']} points, "
              f"{len(d['boards'])} board(s)", file=sys.stderr)


if __name__ == "__main__":
    main()
