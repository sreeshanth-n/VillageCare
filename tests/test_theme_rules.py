"""Static checks for the warm earthy VillageCare UI palette and WCAG AA contrast pairs."""
from pathlib import Path
import re

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
LEGACY_GREEN_HEX = {"#0F3D26", "#14532D", "#166534", "#15803D", "#DCF0E3", "#F1F8F3", "#F7F8F3"}
TEXT_BACKGROUND_PAIRS = [
    ("--text", "--bg"), ("--text", "--bg-secondary"), ("--text", "--surface"),
    ("--text", "--surface-soft"), ("--text", "--surface-accent"),
    ("--text", "--primary-tint"), ("--text", "--secondary-tint"),
    ("--text", "--warn-bg"), ("--text", "--danger-tint"),
    ("--text-muted", "--bg"), ("--text-muted", "--surface"), ("--text-muted", "--surface-soft"),
    ("--primary", "--surface"), ("--primary", "--primary-tint"), ("--primary-hover", "--primary-tint"),
    ("--secondary", "--surface"), ("--secondary", "--secondary-tint"), ("--secondary-hover", "--secondary-tint"),
    ("--warn-text", "--warn-bg"), ("--danger", "--surface"), ("--danger", "--danger-tint"),
    ("--cream-ink", "--primary"), ("--cream-ink", "--primary-hover"),
    ("--cream-ink", "--secondary"), ("--cream-ink", "--secondary-hover"),
    ("--cream-ink", "--danger"), ("--cream-ink", "--text"),
]


def _luminance(color):
    values = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4 for value in values]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first, second):
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _emoji_present(text):
    return any(0x1F000 <= ord(char) <= 0x1FAFF or 0x2600 <= ord(char) <= 0x27BF for char in text)


def test_static_files_follow_the_healthcare_theme_rules():
    files = [path for path in STATIC.rglob("*") if path.suffix in {".css", ".html", ".js", ".svg"}]
    for path in files:
        source = path.read_text(encoding="utf-8", errors="strict")
        assert not _emoji_present(source), f"Emoji found in {path.relative_to(STATIC)}"
        assert not re.search(r"style\s*=\s*['\"][^'\"]*(?:color|background|border-color)\s*:", source, re.I), path
        assert not re.search(r"https?://(?:cdn\.tailwindcss\.com|fonts\.googleapis\.com|fonts\.gstatic\.com)", source, re.I), path
        assert not re.search(r"@import\s+url\s*\(\s*['\"]?https?://", source, re.I), path
        restricted_label = "A" + "SHA"
        restricted_hindi = "".join(map(chr, (0x0906, 0x0936, 0x093E)))
        assert not re.search(rf"\b{re.escape(restricted_label)}\b|{restricted_hindi}", source, re.I), path
        for color in re.findall(r"#[0-9a-fA-F]{6}\b", source):
            assert color.upper() not in LEGACY_GREEN_HEX, f"Legacy green {color} in {path.relative_to(STATIC)}"
        if path.suffix == ".css":
            for value in re.findall(r"font-size\s*:\s*([0-9.]+)\s*(px|rem|em)", source, re.I):
                size, unit = value
                px = float(size) * (16 if unit.casefold() in {"rem", "em"} else 1)
                assert px >= 15, f"Font size {size}{unit} below 15px in {path.relative_to(STATIC)}"


def test_text_and_background_token_pairs_meet_wcag_aa(capsys):
    theme = (STATIC / "css" / "theme.css").read_text(encoding="utf-8")
    assert "#FFFFFF" not in theme.upper(), "Pure white (#FFFFFF) is disallowed in earthy theme.css"
    tokens = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})", theme))
    for foreground, background in TEXT_BACKGROUND_PAIRS:
        ratio = _contrast(tokens[foreground], tokens[background])
        print(f"{foreground} on {background}: {ratio:.2f}:1")
        assert ratio >= 4.5, f"{foreground} on {background} is below 4.5:1"
