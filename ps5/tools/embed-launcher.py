"""Create console launcher metadata; adapted from Orbit Store's embed-launcher.py."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
out = root / "build/generated/launcher.h"
out.parent.mkdir(parents=True, exist_ok=True)
manifest = json.loads((root / "launcher/sce_sys/param.json").read_text())
manifest["deeplinkUri"] = "http://127.0.0.1:34179/"
parts = []
for name, data in [("launcher_manifest", (json.dumps(manifest, indent=2) + "\n").encode()),
                   ("launcher_icon", (root / "launcher/sce_sys/icon0.png").read_bytes())]:
    parts.append("static const unsigned char " + name + "[] = {" + ",".join(str(b) for b in data) + "};\n")
out.write_text("".join(parts))
