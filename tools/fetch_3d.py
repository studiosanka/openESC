"""Fetch the EasyEDA/LCSC 3D models for the library parts (stdlib only) and convert them to VRML.

For every hardware/lib/lcsc_raw/*.json: read the footprint's 3D-model reference (uuid, origin, rotation), download the
OBJ (https://modules.easyeda.com/3dmodel/<uuid>), cache it in hardware/lib/lcsc_raw/3d/, write
hardware/lib/OpenESC.3dshapes/<footprint>.wrl and <footprint>.json (offset / rotation for the .kicad_mod).
3D models: (c) JLCEDA/EasyEDA Official Library, see README "Third-party data".
"""
import json, pathlib, re, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "hardware" / "lib" / "lcsc_raw"
CACHE = RAW / "3d"
SHAPES = ROOT / "hardware" / "lib" / "OpenESC.3dshapes"
U = 0.254   # EasyEDA unit = 10 mil


def get(uuid):
    f = CACHE / (uuid + ".obj")
    if not f.exists():
        req = urllib.request.Request("https://modules.easyeda.com/3dmodel/" + uuid, headers={"User-Agent": "Mozilla/5.0"})
        f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return f.read_text(encoding="utf-8", errors="replace")


def obj_to_wrl(text):
    verts, mats, cur, faces = [], {}, None, {}
    for l in text.splitlines():
        t = l.split()
        if not t:
            continue
        if t[0] == "v":
            verts.append(tuple(float(a) for a in t[1:4]))
        elif t[0] == "newmtl":
            cur = t[1]
        elif t[0] == "Kd" and cur is not None:
            mats[cur] = tuple(float(a) for a in t[1:4])
        elif t[0] == "usemtl":
            cur = t[1]
            faces.setdefault(cur, [])
        elif t[0] == "f":
            idx = [int(a.split("/")[0]) - 1 for a in t[1:]]
            faces.setdefault(cur, []).append(idx)
    out = ["#VRML V2.0 utf8"]
    for m, fl in faces.items():
        if not fl:
            continue
        col = mats.get(m, (0.5, 0.5, 0.5))
        out.append("Shape { appearance Appearance { material Material { diffuseColor %g %g %g } } geometry IndexedFaceSet { solid FALSE coord Coordinate { point [" % col)
        out.append(", ".join("%.4f %.4f %.4f" % v for v in verts) + "] } coordIndex [")
        out.append(", ".join(" ".join(str(i) for i in f) + " -1" for f in fl) + "] } }")
    return "\n".join(out) + "\n"


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    SHAPES.mkdir(parents=True, exist_ok=True)
    n = 0
    in_design = {v["lcsc"] for v in json.loads((ROOT / "hardware" / "lib" / "parts.json").read_text(encoding="utf-8")).values()}
    for f in sorted(RAW.glob("*.json")):
        if f.stem not in in_design:
            continue
        d = json.loads(f.read_text(encoding="utf-8"))["result"]["packageDetail"]["dataStr"]
        pkg = d["head"]["c_para"]["package"]
        node = next((l for l in d["shape"] if l.startswith("SVGNODE")), None)
        if node is None:
            continue
        a = json.loads(node.split("~", 1)[1])["attrs"]
        pads = [l.split("~") for l in d["shape"] if l.startswith("PAD")]
        pad1 = next((p for p in pads if p[8] == "1"), pads[0])
        p1x, p1y = float(pad1[2]), float(pad1[3])
        ox, oy = (float(v) for v in a["c_origin"].split(","))
        rot = [float(v) for v in a["c_rotation"].split(",")]
        meta = {"offset": [round((ox - p1x) * U, 4), round((oy - p1y) * U, 4), 0.0], "rotate": rot, "z": float(a["z"]) * U,
                "lcsc": f.stem, "uuid": a["uuid"]}
        (SHAPES / (pkg + ".wrl")).write_text(obj_to_wrl(get(a["uuid"])), encoding="utf-8")
        (SHAPES / (pkg + ".json")).write_text(json.dumps(meta, indent=1), encoding="utf-8")
        n += 1
        print(f.stem, pkg, meta["offset"], rot)
    print("models:", n)


if __name__ == "__main__":
    main()
