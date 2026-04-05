import re
import sys

CODE_SUFFIX_RE = re.compile(r"\s*\(([A-Za-z0-9]{2,}-\d{2,})\)\s*$")


def process_deck(text):
    lines = text.strip().split('\n')
    result = []
    for line in lines:
        line = line.strip()
        if line and line[0].isdigit():
            # Replace commas and periods with " - "
            line = re.sub(r'[,.]', ' - ', line)
            # Ignore trailing set codes like "(SFD-193)" if present.
            line = CODE_SUFFIX_RE.sub("", line).strip()
            result.append(line)
    return '\n'.join(result)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        with open(sys.argv[1], 'r') as f:
            text = f.read()
    else:
        text = sys.stdin.read()

    print(process_deck(text))
