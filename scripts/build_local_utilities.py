"""Build the small offline utility stylesheet from utility classes in static pages."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
SCALE = {"0": "0", "0.5": ".125rem", "1": ".25rem", "1.5": ".375rem", "2": ".5rem",
         "2.5": ".625rem", "3": ".75rem", "3.5": ".875rem", "4": "1rem", "5": "1.25rem",
         "6": "1.5rem", "7": "1.75rem", "8": "2rem", "9": "2.25rem", "10": "2.5rem",
         "12": "3rem", "16": "4rem", "20": "5rem", "24": "6rem", "48": "12rem", "60": "15rem", "72": "18rem"}
COLORS = {"white": "var(--surface)", "black": "#000000", "transparent": "transparent",
          "green-50": "var(--green-50)", "green-100": "var(--green-100)", "green-600": "var(--green-600)",
          "green-700": "var(--green-700)", "green-800": "var(--green-800)", "green-900": "var(--green-900)",
          "emerald-50": "var(--green-50)", "emerald-200": "var(--green-100)", "emerald-500": "var(--green-700)",
          "emerald-600": "var(--green-700)", "emerald-700": "var(--green-700)", "emerald-900": "var(--green-900)",
          "amber-50": "var(--warn-bg)", "amber-200": "var(--warn-text)", "amber-300": "var(--warn-text)",
          "amber-600": "var(--warn-text)", "amber-800": "var(--warn-text)", "amber-900": "var(--warn-text)",
          "red-50": "var(--warn-bg)", "red-200": "var(--danger)", "red-400": "var(--danger)",
          "red-600": "var(--danger)", "red-700": "var(--danger)", "red-900": "var(--danger)",
          "rose-50": "var(--warn-bg)", "rose-200": "var(--danger)", "rose-900": "var(--danger)",
          "slate-100": "var(--green-50)", "slate-200": "var(--border)", "slate-700": "var(--text-muted)", "slate-800": "var(--text)"}


def declaration(token: str):
    if token in {"flex", "inline-flex", "grid", "inline-grid", "block", "inline-block", "hidden", "contents"}:
        return {"flex": "display:flex", "inline-flex": "display:inline-flex", "grid": "display:grid", "inline-grid": "display:inline-grid", "block": "display:block", "inline-block": "display:inline-block", "hidden": "display:none!important", "contents": "display:contents"}[token]
    fixed = {"flex-col": "flex-direction:column", "flex-row": "flex-direction:row", "flex-wrap": "flex-wrap:wrap", "flex-nowrap": "flex-wrap:nowrap", "flex-1": "flex:1 1 0%", "flex-none": "flex:none", "grow": "flex-grow:1", "shrink-0": "flex-shrink:0", "items-center": "align-items:center", "items-start": "align-items:flex-start", "items-end": "align-items:flex-end", "justify-center": "justify-content:center", "justify-between": "justify-content:space-between", "justify-end": "justify-content:flex-end", "justify-start": "justify-content:flex-start", "text-center": "text-align:center", "text-left": "text-align:left", "text-right": "text-align:right", "font-bold": "font-weight:700", "font-extrabold": "font-weight:800", "font-semibold": "font-weight:600", "font-medium": "font-weight:500", "font-normal": "font-weight:400", "uppercase": "text-transform:uppercase", "capitalize": "text-transform:capitalize", "underline": "text-decoration:underline", "italic": "font-style:italic", "not-italic": "font-style:normal", "cursor-pointer": "cursor:pointer", "cursor-not-allowed": "cursor:not-allowed", "overflow-hidden": "overflow:hidden", "overflow-auto": "overflow:auto", "overflow-y-auto": "overflow-y:auto", "overflow-x-auto": "overflow-x:auto", "whitespace-pre-line": "white-space:pre-line", "whitespace-pre-wrap": "white-space:pre-wrap", "whitespace-nowrap": "white-space:nowrap", "break-words": "overflow-wrap:break-word", "relative": "position:relative", "absolute": "position:absolute", "fixed": "position:fixed", "sticky": "position:sticky", "top-0": "top:0", "inset-0": "inset:0", "mx-auto": "margin-left:auto;margin-right:auto", "min-w-0": "min-width:0", "w-full": "width:100%", "h-full": "height:100%", "h-screen": "height:100vh", "w-screen": "width:100vw", "max-h-full": "max-height:100%", "max-h-60": "max-height:15rem", "min-h-screen": "min-height:100vh", "min-h-48": "min-height:12rem", "min-h-[180px]": "min-height:180px", "min-h-[72px]": "min-height:72px", "max-w-3xl": "max-width:48rem", "max-w-7xl": "max-width:80rem", "max-w-md": "max-width:28rem", "max-w-lg": "max-width:32rem", "max-w-xl": "max-width:36rem", "max-w-[500px]": "max-width:500px", "h-[calc(100vh-100px)]": "height:calc(100vh - 100px)", "truncate": "overflow:hidden;text-overflow:ellipsis;white-space:nowrap", "line-clamp-2": "display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden", "line-clamp-3": "display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden", "animate-spin": "animation:spin 1s linear infinite"}
    if token in fixed:
        return fixed[token]
    if token.startswith("grid-cols-") and token[10:].isdigit():
        return f"grid-template-columns:repeat({token[10:]},minmax(0,1fr))"
    if token.startswith("col-span-") and token[9:].isdigit():
        return f"grid-column:span {token[9:]}/span {token[9:]}"
    if token in {"col-span-full"}:
        return "grid-column:1/-1"
    if token.startswith("gap-") and token[4:] in SCALE:
        return f"gap:{SCALE[token[4:]]}"
    if token.startswith("space-y-") and token[8:] in SCALE:
        return f"--space-y:{SCALE[token[8:]]}"
    if token.startswith("space-x-") and token[8:] in SCALE:
        return f"--space-x:{SCALE[token[8:]]}"
    m = re.fullmatch(r"(m|mx|my|mt|mb|ml|mr|p|px|py|pt|pb|pl|pr)-([0-9.]+|auto)", token)
    if m:
        prop, amount = m.groups()
        value = "auto" if amount == "auto" else SCALE.get(amount)
        if value is None: return None
        props = {"m": ("margin",), "mx": ("margin-left", "margin-right"), "my": ("margin-top", "margin-bottom"), "mt": ("margin-top",), "mb": ("margin-bottom",), "ml": ("margin-left",), "mr": ("margin-right",), "p": ("padding",), "px": ("padding-left", "padding-right"), "py": ("padding-top", "padding-bottom"), "pt": ("padding-top",), "pb": ("padding-bottom",), "pl": ("padding-left",), "pr": ("padding-right",)}[prop]
        return ";".join(f"{item}:{value}" for item in props)
    m = re.fullmatch(r"(w|h|min-h|min-w|max-w|max-h)-([0-9.]+)", token)
    if m and m.group(2) in SCALE:
        prop = {"w": "width", "h": "height", "min-h": "min-height", "min-w": "min-width", "max-w": "max-width", "max-h": "max-height"}[m.group(1)]
        return f"{prop}:{SCALE[m.group(2)]}"
    m = re.fullmatch(r"text-(xs|sm|base|lg|xl|2xl|3xl)", token)
    if m:
        size = {"xs": "15px", "sm": "15px", "base": "inherit", "lg": "1.125rem", "xl": "1.25rem", "2xl": "1.5rem", "3xl": "1.875rem"}[m.group(1)]
        return f"font-size:{size}"
    m = re.fullmatch(r"text-\[(.+)\]", token)
    if m: return f"color:{m.group(1)}"
    m = re.fullmatch(r"bg-\[(.+)\]/(\d+)", token)
    if m: return f"background-color:color-mix(in srgb,{m.group(1)} {m.group(2)}%,transparent)"
    m = re.fullmatch(r"(text|bg|border|ring)-([a-z]+-[0-9]+|white|black|transparent)", token)
    if m and m.group(2) in COLORS:
        prop = {"text": "color", "bg": "background-color", "border": "border-color", "ring": "--ring-color"}[m.group(1)]
        return f"{prop}:{COLORS[m.group(2)]}"
    m = re.fullmatch(r"(bg|border|text)-\[(.+)\]", token)
    if m:
        prop = {"bg": "background-color", "border": "border-color", "text": "color"}[m.group(1)]
        return f"{prop}:{m.group(2)}"
    m = re.fullmatch(r"border(?:-(b|t|l|r))?(?:-(2))?", token)
    if m:
        side, width = m.groups(); prop = "border" + ("-" + {"b":"bottom", "t":"top", "l":"left", "r":"right"}[side] if side else "")
        return f"{prop}-width:{'2px' if width else '1.5px'};{prop}-style:solid"
    m = re.fullmatch(r"rounded(?:-(sm|md|lg|xl|2xl|full|none))?", token)
    if m:
        radius = {None: "6px", "sm": "6px", "md": "8px", "lg": "8px", "xl": "8px", "2xl": "8px", "full": "9999px", "none": "0"}[m.group(1)]
        return f"border-radius:{radius}"
    if token.startswith("leading-"):
        return {"leading-none":"line-height:1", "leading-tight":"line-height:1.25", "leading-snug":"line-height:1.375", "leading-normal":"line-height:1.5", "leading-relaxed":"line-height:1.625", "leading-loose":"line-height:2"}.get(token)
    if token.startswith("tracking-"):
        return {"tracking-tight":"letter-spacing:-.025em", "tracking-wide":"letter-spacing:.025em", "tracking-wider":"letter-spacing:.05em", "tracking-widest":"letter-spacing:.1em"}.get(token)
    return None


def main():
    tokens = set()
    for path in list(STATIC.rglob("*.html")) + list(STATIC.rglob("*.js")):
        source = path.read_text(encoding="utf-8", errors="ignore")
        for value in re.findall(r'class="([^"]+)"', source):
            tokens.update(value.split())
        for value in re.findall(r'"([^"\n]{2,})"|\'([^\'\n]{2,})\'', source):
            tokens.update((value[0] or value[1]).split())
    rules = []
    for original in sorted(tokens):
        variant = None; token = original
        if ":" in token:
            variant, token = token.split(":", 1)
            if variant not in {"sm", "md", "lg", "hover", "focus", "focus-visible", "disabled"}: continue
        prop = declaration(token)
        if not prop: continue
        selector = f'[class~="{original}"]'
        if token.startswith("space-y-"):
            value = prop.split(":", 1)[1]
            selector += " > :not([hidden]) ~ :not([hidden])"; prop = f"margin-top:{value}"
        if token.startswith("space-x-"):
            value = prop.split(":", 1)[1]
            selector += " > :not([hidden]) ~ :not([hidden])"; prop = f"margin-left:{value}"
        rule = f"{selector}{{{prop}}}"
        if variant in {"sm", "md", "lg"}:
            width = {"sm":"640px", "md":"768px", "lg":"1024px"}[variant]
            rule = f"@media(min-width:{width}){{{rule}}}"
        elif variant == "hover": rule = f"@media(hover:hover){{{selector}:hover{{{prop}}}}}"
        elif variant in {"focus", "focus-visible"}: rule = f"{selector}:{variant}{{{prop}}}"
        elif variant == "disabled": rule = f"{selector}:disabled{{{prop}}}"
        rules.append(rule)
    rules += ["[class*='space-y-'] > :not([hidden]) ~ :not([hidden]){margin-top:var(--space-y,0)}", "[class*='space-x-'] > :not([hidden]) ~ :not([hidden]){margin-left:var(--space-x,0)}", "@keyframes spin{to{transform:rotate(360deg)}}"]
    (STATIC / "css" / "utilities.css").write_text("/* Locally generated offline layout utilities. */\n" + "\n".join(rules) + "\n", encoding="utf-8")
    print(f"Wrote app/static/css/utilities.css with {len(rules)} rules.")


if __name__ == "__main__":
    main()
