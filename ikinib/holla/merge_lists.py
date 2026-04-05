import re
from collections import defaultdict

def parse_decklist(decklist_text: str) -> dict[str, int]:
    """
    Parse decklist text into {card_name: count}.
    Rules:
    - Lines must start with a number to be included.
    - Section headers / legend lines without leading number are ignored.
    - Duplicate card names across sections are summed.
    """
    card_counts = defaultdict(int)
    line_pattern = re.compile(r"^\s*(\d+)\s+(.+?)\s*$")

    for line in decklist_text.splitlines():
        m = line_pattern.match(line)
        if not m:
            continue  # ignore lines with no leading number
        count = int(m.group(1))
        card_name = m.group(2)
        card_counts[card_name] += count