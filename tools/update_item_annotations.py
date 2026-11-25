#!/usr/bin/env python3
"""Add max-socket and weapon-speed annotations to Will item names.

The annotations are static strings in ``item-names.json``.  This script reads
the current D2R base tables (directly from the Steam client when possible),
computes the values, and rewrites only the ``zhCN`` / ``zhTW`` fields of base
item entries.

Format (single bracket; ``·`` separates socket and speed):

    Name|普[底3-6孔·速0]      useful socket range, upper bound = max sockets
    Name|精[最6孔·速-10]      max sockets only (3+; no useful range recorded)
    Name|普[底3-4孔:467/E700] armor with max defense
    Name|普[速0]              weapon with max sockets below 3

Run ``python3 tools/update_item_annotations.py --dry-run`` first.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import d2r_casc
except ImportError:  # direct execution from the repo root
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import d2r_casc

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ITEM_NAMES = (
    REPO_ROOT / "Will.mpq/Data/Local/Lng/Strings/item-names.json"
)
BASE_DATA_DIR = REPO_ROOT / "tools/base-data"

TIER_RE = re.compile(
    r"^(?P<prefix>.*\|(?:普|扩|擴|精)[轻輕中重]?)(?P<rest>.*)$", re.S
)
# Old zhCN has "孔"; old zhTW omits it.  New format always has it.
USEFUL_RE = re.compile(
    r"\[底(?P<num>[0-9①-⑨-]+)(?:孔)?"
    r"(?P<def>:[^\]·]*)?(?:·速-?\d+)?\]"
)
MAX_RE = re.compile(r"\[最(?P<num>[0-9①-⑨]+)(?:孔)?(?:·速-?\d+)?\]")
SPEED_RE = re.compile(r"\[速-?\d+\]")
CIRCLED = "①②③④⑤⑥⑦⑧⑨"
CIRCLED_TO_ASCII = str.maketrans(CIRCLED, "123456789")


@dataclass(frozen=True)
class BaseInfo:
    code: str
    name: str
    category: str  # "weap" or "armo"
    type_code: str
    speed: int | None
    max_sockets: int


@dataclass
class Change:
    code: str
    lang: str
    old: str
    new: str


def _int(value: object) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


def read_table(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def max_sockets(row: dict[str, str], itemtypes: dict[str, dict[str, str]]) -> int:
    """Actual high-ilvl socket cap: base cap, inventory grid, item-type cap."""
    if str(row.get("hasinv", "1")).strip() == "0":
        return 0
    gemsockets = _int(row.get("gemsockets"))
    inventory = _int(row.get("invwidth")) * _int(row.get("invheight"))
    type_row = itemtypes.get((row.get("type") or "").strip())
    type_cap = _int(type_row.get("MaxSockets3")) if type_row else 0
    return min(6, gemsockets, inventory, type_cap)


def load_base_info(
    weapons: list[dict[str, str]],
    armor: list[dict[str, str]],
    itemtypes: list[dict[str, str]],
) -> dict[str, BaseInfo]:
    types = {
        (row.get("Code") or "").strip(): row
        for row in itemtypes
        if (row.get("Code") or "").strip()
    }
    result: dict[str, BaseInfo] = {}
    for category, rows in (("weap", weapons), ("armo", armor)):
        for row in rows:
            code = (row.get("code") or "").strip()
            if not code:
                continue
            type_code = (row.get("type") or "").strip()
            if type_code not in types:
                print(
                    f"warning: {code} has unknown item type {type_code!r}; skipping",
                    file=sys.stderr,
                )
                continue
            speed = None
            if category == "weap":
                speed = _int(row.get("speed"))
            info = BaseInfo(
                code=code,
                name=(row.get("name") or "").strip(),
                category=category,
                type_code=type_code,
                speed=speed,
                max_sockets=max_sockets(row, types),
            )
            if code in result:
                print(
                    f"warning: duplicate base code {code}; keeping first row",
                    file=sys.stderr,
                )
                continue
            result[code] = info
    return result


def parse_nums(value: str) -> list[int]:
    translated = value.translate(CIRCLED_TO_ASCII)
    # Socket counts are single digits; iterate characters so "456" is
    # interpreted as 4/5/6 rather than four hundred fifty-six.
    return sorted({int(char) for char in translated if char.isdigit()})


def format_num(value: int, lang: str) -> str:
    if lang == "zhTW" and 1 <= value <= 9:
        return CIRCLED[value - 1]
    return str(value)


def split_name(value: str) -> tuple[str, str] | None:
    match = TIER_RE.match(value)
    if not match:
        return None
    return match.group("prefix"), match.group("rest")


def annotate(value: str, info: BaseInfo, lang: str) -> str | None:
    split = split_name(value)
    if split is None:
        return None
    prefix, rest = split

    useful: list[int] = []
    defense = ""
    match = USEFUL_RE.search(rest)
    if match:
        useful = parse_nums(match.group("num"))
        defense = match.group("def") or ""
        rest = rest[:match.start()] + rest[match.end():]
    rest = MAX_RE.sub("", rest)
    rest = SPEED_RE.sub("", rest)
    leftover = rest.strip()

    socket_text = ""
    if useful:
        low, high = useful[0], useful[-1]
        if info.max_sockets > high:
            high = info.max_sockets
        elif info.max_sockets and info.max_sockets < high:
            print(
                f"warning: {info.code} useful sockets {useful} exceed "
                f"max {info.max_sockets}; keeping the recorded range",
                file=sys.stderr,
            )
        if low == high:
            socket_text = f"底{format_num(low, lang)}孔"
        else:
            socket_text = (
                f"底{format_num(low, lang)}-{format_num(high, lang)}孔"
            )
        socket_text += defense
    elif info.max_sockets >= 3:
        socket_text = f"最{format_num(info.max_sockets, lang)}孔"

    speed_text = ""
    if info.category == "weap" and info.speed is not None:
        speed_text = f"速{info.speed}"

    parts = [part for part in (socket_text, speed_text) if part]
    bracket = f"[{'·'.join(parts)}]" if parts else ""
    return prefix + bracket + leftover


def load_tables(args: argparse.Namespace) -> tuple[Path, str]:
    if args.base_data_dir:
        directory = Path(args.base_data_dir).expanduser()
        if not all((directory / name).is_file() for name in d2r_casc.DEFAULT_TABLES):
            raise SystemExit(f"missing base tables under {directory}")
        return directory, f"base data {directory}"

    if not args.no_extract:
        game = d2r_casc.find_game_dir(args.game_dir)
        if game is not None:
            print(f"Reading current D2R tables from {game} ...")
            d2r_casc.extract_tables(game, output_dir=BASE_DATA_DIR)
            return BASE_DATA_DIR, f"client {game}"

    if all((BASE_DATA_DIR / name).is_file() for name in d2r_casc.DEFAULT_TABLES):
        if not args.no_extract:
            print("warning: D2R install not found; using tools/base-data", file=sys.stderr)
        return BASE_DATA_DIR, f"base data {BASE_DATA_DIR}"

    raise SystemExit(
        "Could not find the D2R client and tools/base-data is empty.\n"
        "Run: python3 tools/d2r_casc.py -o tools/base-data\n"
        "or pass --game-dir /path/to/Diablo II Resurrected"
    )


def write_item_names(path: Path, data: list[dict[str, str]]) -> None:
    raw = path.read_bytes()
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    newline = "\r\n" if b"\r\n" in raw else "\n"

    text = json.dumps(data, ensure_ascii=False, indent=2)
    text = text.replace("\n", newline)
    if not text.endswith(newline):
        text += newline
    output = bom + text.encode("utf-8")

    # Validate before replacing the file.
    json.loads(output.decode("utf-8-sig"))
    path.write_bytes(output)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--item-names",
        type=Path,
        default=DEFAULT_ITEM_NAMES,
        help="path to item-names.json",
    )
    parser.add_argument("--game-dir", help="D2R install directory")
    parser.add_argument(
        "--base-data-dir",
        help="directory containing weapons.txt, armor.txt and itemtypes.txt",
    )
    parser.add_argument(
        "--no-extract",
        action="store_true",
        help="use tools/base-data instead of reading the client",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show a summary without writing item-names.json",
    )
    args = parser.parse_args(argv)

    table_dir, source = load_tables(args)
    print(f"Using {source}")
    weapons = read_table(table_dir / "weapons.txt")
    armor = read_table(table_dir / "armor.txt")
    itemtypes = read_table(table_dir / "itemtypes.txt")
    base = load_base_info(weapons, armor, itemtypes)
    print(f"Loaded {len(base)} base items")

    item_names_path = args.item_names
    raw = item_names_path.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    by_key = {entry.get("Key"): entry for entry in data}

    changes: list[Change] = []
    base_without_tier: list[str] = []
    for code, info in sorted(base.items()):
        entry = by_key.get(code)
        if entry is None:
            print(f"warning: base code {code} has no item-names entry", file=sys.stderr)
            continue
        seen_tier = False
        for lang in ("zhCN", "zhTW"):
            old = entry.get(lang) or ""
            new = annotate(old, info, lang)
            if new is None:
                continue
            seen_tier = True
            if new != old:
                changes.append(Change(code, lang, old, new))
                entry[lang] = new
        if not seen_tier:
            base_without_tier.append(code)

    base_like_not_in_data = []
    for entry in data:
        key = entry.get("Key") or ""
        if key in base:
            continue
        for lang in ("zhCN", "zhTW"):
            value = entry.get(lang) or ""
            if split_name(value) is not None:
                base_like_not_in_data.append(key)
                break

    speed_count = len(
        {
            change.code
            for change in changes
            if base[change.code].category == "weap"
        }
    )
    max_added = sum(
        1 for change in changes if "最" in change.new and "最" not in change.old
    )
    print(f"Changed entries: {len(changes)} ({speed_count} weapons with speed)")
    print(f"New max-socket markers: {max_added}")
    if base_without_tier:
        print(
            "Base rows without a tier marker (quest/potion, skipped): "
            + ", ".join(sorted(base_without_tier))
        )
    if base_like_not_in_data:
        print(
            "Base-like names not in current base tables (skipped): "
            + ", ".join(sorted(set(base_like_not_in_data)))
        )

    for change in changes[:12]:
        print(f"  {change.code} {change.lang}: {change.old} -> {change.new}")
    if len(changes) > 12:
        print(f"  ... and {len(changes) - 12} more")

    if args.dry_run:
        print("Dry run; item-names.json was not written.")
        return 0
    if not changes:
        print("No changes; item-names.json is already up to date.")
        return 0

    write_item_names(item_names_path, data)
    print(f"Wrote {item_names_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
