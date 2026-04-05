import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

LINE_PATTERN = re.compile(r"^\s*(\d+)\s+(.+?)\s*$")
CODE_SUFFIX_RE = re.compile(r"\s*\(([A-Za-z0-9]{2,}-\d{2,})\)\s*$")


def parse_decklist(text: str) -> dict[str, int]:
    card_counts: defaultdict[str, int] = defaultdict(int)

    for line in text.splitlines():
        match = LINE_PATTERN.match(line)
        if not match:
            continue

        count = int(match.group(1))
        card_name = match.group(2)
        # Support formats like: "2 Not So Fast (SFD-045)" by ignoring trailing set codes.
        card_name = CODE_SUFFIX_RE.sub("", card_name).strip()
        card_counts[card_name] += count

    return dict(card_counts)


def parse_decklists_dir(decklists_dir: Path) -> dict[str, dict[str, int]]:
    parsed: dict[str, dict[str, int]] = {}

    for txt_file in sorted(decklists_dir.rglob("*.txt")):
        parsed[str(txt_file.relative_to(decklists_dir))] = parse_decklist(
            txt_file.read_text(encoding="utf-8")
        )

    return parsed


def merge_decklists(decklists: dict[str, dict[str, int]]) -> dict[str, int]:
    master_decklist: dict[str, int] = {}
    for deck in decklists.values():
        for card_name, card_count in deck.items():
            if card_name in master_decklist:
                master_decklist[card_name] = max(master_decklist[card_name], card_count)
            else:
                master_decklist[card_name] = card_count
    return master_decklist


def clean_decklist(decklist: dict[str, int]) -> str:
    lines: list[str] = []
    for card_name in sorted(decklist):
        clean_card_name = re.sub(r"[,]", " -", card_name)
        lines.append(f"{decklist[card_name]} {clean_card_name}")
    return "\n".join(lines)


def clean_decklists(decklists: dict[str, dict[str, int]]) -> str:
    blocks: list[str] = []
    for deck_name in decklists:
        blocks.append(f"{deck_name}:")
        blocks.append(clean_decklist(decklists[deck_name]) or "(empty)")
        blocks.append("")
    return "\n".join(blocks).rstrip()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Parse all .txt decklists under a directory into card-count dictionaries."
    )
    parser.add_argument(
        "--decklists-dir",
        default="decklists",
        help="Directory to scan recursively for .txt files (default: decklists)",
    )
    parser.add_argument(
        "--output",
        default="decklists_parsed.json",
        help="Output JSON file path (default: decklists_parsed.json)",
    )

    args = parser.parse_args()

    decklists_dir = Path(args.decklists_dir)
    if not decklists_dir.exists() or not decklists_dir.is_dir():
        raise SystemExit(f"Directory not found: {decklists_dir}")

    parsed = parse_decklists_dir(decklists_dir)

    output_path = Path(args.output)
    output_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=True), encoding="utf-8")

    print(f"Parsed {len(parsed)} decklist file(s) into {output_path}")


if __name__ == "__main__":
    main()
