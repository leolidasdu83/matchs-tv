"""Assemble docs/logique.js et widget/affichage.js en un seul script à copier dans Scriptable."""
import re
from pathlib import Path
R = Path(__file__).resolve().parent.parent


def fabriquer():
    logique = (R / "docs/logique.js").read_text("utf-8")
    noms = re.findall(r"^export (?:const|function) (\w+)", logique, re.M)
    corps = re.sub(r"^export ", "", logique, flags=re.M)
    return ("// Variables used by Scriptable.\n// These must be at the very top of the file. Do not edit.\n// icon-color: green; icon-glyph: tv;\n"
            "// Matchs télé. Fichier fabriqué par widget/fabriquer.py : ne pas le modifier ici.\n"
            f"const L = (() => {{\n{corps}\nreturn {{ {', '.join(noms)} }};\n}})();\n\n" + (R / "widget/affichage.js").read_text("utf-8"))


if __name__ == "__main__":
    (R / "docs/widget.js").write_text(fabriquer(), "utf-8", newline="\n")
