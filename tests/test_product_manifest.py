"""galivelop-product.json: el manifiesto que lee el marketplace (MKT-1, P-wffbca)."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Release v0.2.0, la última publicada: los nombres que el empaquetado de Tauri da a los archivos.
RELEASE_ASSETS = ["gvsd-app_0.2.0_amd64.deb", "gvsd-app_0.2.0_x64-setup.exe", "gvsd-app_0.2.0_x86_64.AppImage",
                  "SHA256SUMS"]


ASSET = re.compile(r"^(?!\*+$)[^/?\[\]{}\s\x00-\x1f\x7f-\x9f]+$")
ALLOWED = {"linux-x64": {"appimage", "deb", "script", "plugin"}, "windows-x64": {"nsis", "script", "plugin"}}


def load():
    manifest = json.loads((ROOT / "galivelop-product.json").read_text(encoding="utf-8"))
    return manifest, None


def problems(m):
    """Las reglas del esquema del marketplace (fijado en d71f8d9, galivelop-product.schema.json), a mano: el
    validador de gart no admite `not` ni `if`. Devuelve los fallos, vacío si cumple."""
    out = []
    keys = {"schemaVersion", "id", "name", "description", "icon", "license", "website", "platforms"}
    if set(m) != keys:
        out.append(f"claves: {sorted(set(m) ^ keys)}")
    if m.get("schemaVersion") != 1:
        out.append("schemaVersion")
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", str(m.get("id"))) or m.get("id") in ("gl", "en", "assets", "brand"):
        out.append("id")
    for k in ("name", "license"):
        if not str(m.get(k, "")).strip():
            out.append(k)
    d = m.get("description")
    if not isinstance(d, dict) or set(d) != {"es", "gl", "en"} or not all(str(v).strip() for v in d.values()):
        out.append("description")
    icon = str(m.get("icon"))
    if icon.startswith("/") or "\\" in icon or ".." in icon.split("/") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", icon):
        out.append("icon")
    if not re.match(r"^https://[^\s/?#]+([/?#]\S*)?$", str(m.get("website"))):
        out.append("website")
    plats = m.get("platforms")
    if not isinstance(plats, dict) or not plats or set(plats) - set(ALLOWED):
        out.append("platforms")
        return out
    for plat, downloads in plats.items():
        if not downloads:
            out.append(f"{plat}: vacío")
        for dl in downloads:
            if dl.get("type") not in ALLOWED[plat]:
                out.append(f"{plat}: tipo {dl.get('type')}")
            elif dl["type"] in ("appimage", "deb", "nsis") and not ASSET.match(dl.get("asset", "")):
                out.append(f"{plat}: asset {dl.get('asset')}")
            if set(dl) - {"type", "asset", "instructions"}:
                out.append(f"{plat}: claves de la descarga")
    return out


class ProductManifestTest(unittest.TestCase):
    def test_valid_against_marketplace_schema(self):
        manifest, _ = load()
        self.assertEqual([], problems(manifest))

    def test_schema_rejects_missing_language(self):
        manifest, _ = load()
        del manifest["description"]["gl"]
        self.assertEqual(["description"], problems(manifest))

    def test_rejects_nsis_on_linux(self):
        manifest, _ = load()
        manifest["platforms"]["linux-x64"].append({"type": "nsis", "asset": "x"})
        self.assertEqual(["linux-x64: tipo nsis"], problems(manifest))

    def test_icon_exists(self):
        manifest, _ = load()
        self.assertTrue((ROOT / manifest["icon"]).is_file())

    def test_each_asset_pattern_matches_exactly_one_file(self):
        manifest, _ = load()
        for platform, downloads in manifest["platforms"].items():
            for d in downloads:
                rx = re.compile("^" + ".*".join(re.escape(p) for p in d["asset"].split("*")) + "$")
                hits = [a for a in RELEASE_ASSETS if rx.match(a)]
                self.assertEqual(1, len(hits), f"{platform} {d['asset']}: {hits}")


if __name__ == "__main__":
    unittest.main()
