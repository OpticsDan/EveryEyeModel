"""Non-sequential (NS) Zemax OpticStudio eye models, for stray-light work and retinal irradiance.

Written by AI (Claude, by Anthropic) at Dan Gray's direction.

Builds one NS .zmx per model in formats/zemax-ns/, from the same data as the sequential files
(scripts/make_formats.py). Needs OpticStudio Professional or Premium (non-sequential mode) and its ZOS-API, on Windows
with pythonnet:

    python scripts/make_ns_zemax.py                 build every model
    python scripts/make_ns_zemax.py --only arizona-eye-0D
    python scripts/make_ns_zemax.py --probe         print the parameter names OpticStudio gives each object type
    python scripts/make_ns_zemax.py --check         build, then trace each file and report the retinal power

Each file holds the eye alone, cornea apex at the origin, light along +z, millimetres:

  1  Source Ellipse     a collimated disc (rays from a point 1 km behind it) 0.5 mm wider than the pupil, 5 mm in front of the cornea, at the
                         primary wavelength, 1 W (replace it with your instrument)
  2  Cornea             Standard Lens, front and back surfaces of the model, cornea medium
  3  Aqueous            Standard Lens from the cornea back to the lens front, aqueous medium
  4  Iris               absorbing Annulus at the lens front vertex plane; its hole gives a 4 mm entrance pupil
  5  Crystalline lens   Standard Lens, lens medium
  6  Vitreous           Standard Lens from the lens back to the retina; its back face is the retina: Lambertian
                         scatter, reflecting RETINA_R (2 %) and passing the rest
  7  Retina detector    Detector Surface on the retina sphere, just behind it, 100 radial x 36 angular
                         zones: retinal irradiance (W/mm^2)

Media are model glasses with the same nd and Vd as the sequential files. Every refracting face is left uncoated, so
with ray splitting on OpticStudio computes the Fresnel reflections of each face (the cornea and lens reflections used
in stray-light work). Recommended ray-trace settings: ray splitting and polarisation on, minimum relative intensity
1e-6 to keep double reflections.

Saved files are scrubbed: OpticStudio writes its licence number into the VERS line when it saves; that line is reset
to the neutral form the sequential files use.
"""
import argparse
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_formats as F   # noqa: E402

OUT = ROOT / "formats" / "zemax-ns"
EPD_MM = F.EPD_MM
RETINA_R = 0.02                    # retinal reflectance: the share of light the retina scatters back (Lambertian)
APERTURE = dict(cornea=5.5, lens=4.6, retina=11.0)   # clear semi-diameters, mm
SOURCE_Z = -5.0
SOURCE_DIST = 1.0e6                # rays come from a point 1 km behind the disc: collimated to 2.5 microradians


def geometry(m):
    """Vertex z of each surface and the iris radius, from the model's surfaces (cornea apex at 0)."""
    s = [x for x in m["surfaces"]]
    z, zs = 0.0, []
    for x in s:
        zs.append(z)
        if x["thickness_mm"] is not None:
            z += x["thickness_mm"]
    return s, zs, F.stop_radius(m, EPD_MM)


def sag(R, k, r):
    if not R or math.isinf(R):
        return 0.0
    c = 1 / R
    return c * r * r / (1 + math.sqrt(max(0.0, 1 - (1 + k) * c * c * r * r)))


def edge_thickness(front, back, r):
    """Axial thickness at radius r between two surfaces a vertex thickness apart; None where a surface does not reach r."""
    out = front["thickness_mm"]
    for x, sign in ((front, -1), (back, 1)):
        R, k = x["radius_mm"], x.get("conic") or 0.0
        if R and not math.isinf(R) and 1 - (1 + k) * r * r / (R * R) < 0:
            return None
        out += sign * sag(R, k, r)
    return out


MIN_EDGE = 0.05   # mm: the thinnest edge allowed where the crystalline lens's two surfaces approach each other


def lens_aperture(m):
    """Clear semi-diameter of the crystalline lens: APERTURE["lens"], or less where its surfaces would meet first
    (strongly accommodated lenses), keeping an edge of at least MIN_EDGE."""
    lf, lb = m["surfaces"][2], m["surfaces"][3]
    ok = lambda r: (lambda t: t is not None and t >= MIN_EDGE)(edge_thickness(lf, lb, r))
    if ok(APERTURE["lens"]):
        return APERTURE["lens"]
    lo, hi = F.stop_radius(m, EPD_MM), APERTURE["lens"]
    if not ok(lo):
        raise ValueError("%s: the crystalline lens is thinner than %.2f mm inside the pupil" % (m["id"], MIN_EDGE))
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ok(mid) else (lo, mid)
    return round(lo, 4)


def plan(m):
    """The object list as plain data (also used by the tests): type, comment, z, parameters by name, material."""
    s, zs, iris = geometry(m)
    lr = lens_aperture(m)
    glass = lambda i: F.model_glass(s[i])[:2]
    cf, cb, lf, lb, ret = s
    objs = [
        dict(type="SourceEllipse", comment="Source: collimated disc (replace with your instrument)", z=SOURCE_Z,
             par={"# layout rays": 20, "# analysis rays": 1000000, "power": 1.0, "x half width": EPD_MM / 2 + 0.5,
                  "y half width": EPD_MM / 2 + 0.5, "source distance": SOURCE_DIST}),
        dict(type="StandardLens", comment="Cornea", z=zs[0], glass=glass(0),
             par={"radius 1": cf["radius_mm"], "conic 1": cf.get("conic") or 0.0, "clear 1": APERTURE["cornea"],
                  "edge 1": APERTURE["cornea"], "thickness": cf["thickness_mm"], "radius 2": cb["radius_mm"],
                  "conic 2": cb.get("conic") or 0.0, "clear 2": APERTURE["cornea"], "edge 2": APERTURE["cornea"]}),
        dict(type="StandardLens", comment="Aqueous", z=zs[1], glass=glass(1),
             par={"radius 1": cb["radius_mm"], "conic 1": cb.get("conic") or 0.0, "clear 1": APERTURE["cornea"],
                  "edge 1": APERTURE["cornea"], "thickness": cb["thickness_mm"], "radius 2": lf["radius_mm"],
                  "conic 2": lf.get("conic") or 0.0, "clear 2": lr, "edge 2": APERTURE["cornea"]}),
        dict(type="Annulus", comment="Iris: hole for a %.0f mm entrance pupil" % EPD_MM, z=zs[2] - 0.001, material="ABSORB",
             par={"maximum x half width": APERTURE["cornea"], "maximum y half width": APERTURE["cornea"],
                  "minimum x half width": iris, "minimum y half width": iris}),
        dict(type="StandardLens", comment="Crystalline lens", z=zs[2], glass=glass(2),
             par={"radius 1": lf["radius_mm"], "conic 1": lf.get("conic") or 0.0, "clear 1": lr,
                  "edge 1": lr, "thickness": lf["thickness_mm"], "radius 2": lb["radius_mm"],
                  "conic 2": lb.get("conic") or 0.0, "clear 2": lr, "edge 2": lr}),
        dict(type="StandardLens", comment="Vitreous; back face = retina (Lambertian, %.0f %% reflected)" % (100 * RETINA_R),
             z=zs[3], glass=glass(3), retina_face=2,
             par={"radius 1": lb["radius_mm"], "conic 1": lb.get("conic") or 0.0, "clear 1": lr,
                  "edge 1": APERTURE["retina"], "thickness": lb["thickness_mm"], "radius 2": ret["radius_mm"],
                  "conic 2": ret.get("conic") or 0.0, "clear 2": APERTURE["retina"], "edge 2": APERTURE["retina"]}),
        dict(type="DetectorSurface", comment="Retina detector: retinal irradiance", z=zs[4] + 0.001,
             par={"radius": ret["radius_mm"], "conic": ret.get("conic") or 0.0, "maximum aper": APERTURE["retina"],
                  "minimum aper": 0.0, "# radial zones": 100, "# angular zones": 36}),
    ]
    return objs


# ---------------------------------------------------------------- OpticStudio side (ZOS-API)
def connect():
    import clr  # noqa: F401  (pythonnet)
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Zemax", 0, winreg.KEY_READ)
    root = winreg.QueryValueEx(key, "ZemaxRoot")[0]
    import clr as _clr
    _clr.AddReference(str(Path(root) / "ZOS-API" / "Libraries" / "ZOSAPI_NetHelper.dll"))
    import ZOSAPI_NetHelper
    if not ZOSAPI_NetHelper.ZOSAPI_Initializer.Initialize():
        sys.exit("cannot find OpticStudio")
    d = ZOSAPI_NetHelper.ZOSAPI_Initializer.GetZemaxDirectory()
    _clr.AddReference(str(Path(d) / "ZOSAPI.dll"))
    _clr.AddReference(str(Path(d) / "ZOSAPI_Interfaces.dll"))
    import ZOSAPI
    app = ZOSAPI.ZOSAPI_Connection().CreateNewApplication()
    if app is None or not app.IsValidLicenseForAPI:
        sys.exit("OpticStudio refused the ZOS-API connection (licence)")
    return ZOSAPI, app


def par_cells(Z, obj):
    """{lower-case header: cell} for the object's parameter columns."""
    cells = {}
    for k in range(1, 31):
        col = getattr(Z.Editors.NCE.ObjectColumn, "Par%d" % k, None)
        if col is None:
            break
        try:
            c = obj.GetObjectCell(col)
            h = (c.Header or "").strip().lower()
        except Exception:                                  # noqa: BLE001
            break
        if h:
            cells[h] = c
    return cells


def set_par(cells, name, value, comment):
    hits = [h for h in cells if h == name] or [h for h in cells if h.startswith(name)]
    if not hits:
        raise KeyError("%s: no parameter '%s' among %s" % (comment, name, sorted(cells)))
    c = cells[hits[0]]
    if isinstance(value, int) and not isinstance(value, bool):
        try:
            c.IntegerValue = value
            return
        except Exception:                                  # noqa: BLE001
            pass
    c.DoubleValue = float(value)


def build(Z, app, m, probe=False):
    S = app.PrimarySystem
    S.New(False)
    S.MakeNonSequential()
    sd = S.SystemData
    sd.TitleNotes.Title = "%s, non-sequential (EveryEyeModel)" % m["title"]
    waves = m["wavelengths_nm"]
    W = sd.Wavelengths
    while W.NumberOfWavelengths < len(waves):
        W.AddWavelength(0.55, 1.0)
    for i, nm in enumerate(waves, 1):
        w = W.GetWavelength(i)
        w.Wavelength = nm / 1000.0
        w.Weight = 1.0
        if nm == m["primary_nm"]:
            w.MakePrimary()
    nce = S.NCE
    objs = plan(m)
    while nce.NumberOfObjects < len(objs):
        nce.AddObject()
    for i, o in enumerate(objs, 1):
        ob = nce.GetObjectAt(i)
        ob.ChangeType(ob.GetObjectTypeSettings(getattr(Z.Editors.NCE.ObjectType, o["type"])))
        ob.Comment = o["comment"]
        ob.ZPosition = o["z"]
        cells = par_cells(Z, ob)
        if probe:
            print("%-16s %s" % (o["type"], " | ".join(sorted(cells))))
            continue
        for name, v in o["par"].items():
            set_par(cells, name, v, o["comment"])
        if o.get("material"):
            ob.Material = o["material"]
        if o.get("glass"):
            nd, vd = o["glass"]
            sv = ob.MaterialCell.CreateSolveType(Z.Editors.SolveType.MaterialModel)
            if sv._S_MaterialModel is None:
                raise RuntimeError("%s: OpticStudio refused the material (an earlier object is probably invalid)"
                                   % o["comment"])
            sv._S_MaterialModel.IndexNd = nd
            sv._S_MaterialModel.AbbeVd = vd
            ob.MaterialCell.SetSolveData(sv)
        if o.get("retina_face"):
            cs = ob.CoatScatterData
            faces = [cs.GetFaceData(k) for k in range(cs.NumberOfFaces)]
            names = [str(f.FaceName) for f in faces]
            back = [f for f, nm in zip(faces, names) if "back" in nm.lower() or "rear" in nm.lower()]
            if len(back) != 1:
                raise RuntimeError("%s: cannot find the back face among %s" % (o["comment"], names))
            fd = back[0]
            fd.Coating = "I.%02d" % round(100 * (1 - RETINA_R))
            st = fd.CreateScatterModelSettings(Z.Editors.NCE.ObjectScatteringTypes.Lambertian)
            lam = getattr(st, "_S_Lambertian", st)
            lam.ScatterFraction = 1.0
            fd.ChangeScatterModelSettings(st)
            fd.NumberOfRays = 1
            print("  retina face:", fd.FaceName, "coating", fd.Coating, "scatter", fd.CurrentScatterModel, flush=True)
    return S


def scrub_vers(path):
    raw = path.read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "latin-1"
    text = raw.decode(enc)
    new = re.sub(r"^VERS (\d+) [^\r\n]*", r"VERS \1 0 100569", text, count=1, flags=re.M)
    path.write_bytes(new.encode(enc))


def check(Z, S, m, rays=200000):
    """Trace the built file and compare it with what it should do. Two traces, no ray splitting, polarisation on (with it
    off, OpticStudio applies no Fresnel loss):
    1. power on the retina detector against the source share the 4 mm pupil passes, less the cornea's Fresnel
       reflection and the retina's reflectance;
    2. the spot at the fovea: a flat 1.2 mm detector added just in front of the retina vertex (not saved), its RMS
       radius against the sequential file's RMS spot radius (RSCE, on axis, primary wavelength)."""
    objs = plan(m)
    det = len(objs)
    nce = S.NCE

    def trace():
        rt = S.Tools.OpenNSCRayTrace()
        rt.SplitNSCRays = False
        rt.ScatterNSCRays = True
        rt.UsePolarization = True
        rt.IgnoreErrors = True
        rt.SaveRays = False
        rt.ClearDetectors(0)
        rt.RunAndWaitForCompletion()
        rt.Close()

    set_par(par_cells(Z, nce.GetObjectAt(1)), "# analysis rays", rays, "source")
    trace()
    total = nce.GetDetectorData(det, 0, 0, 0.0)[1]
    half = objs[0]["par"]["x half width"]
    n1 = F.model_glass(m["surfaces"][0])[0]
    fresnel = 1 - ((n1 - 1) / (n1 + 1)) ** 2       # the cornea's front face; the inner faces lose well under 0.1 %
    expect = (EPD_MM / 2 / half) ** 2 * fresnel * (1 - RETINA_R)

    # spot at the fovea
    npx, hw = 241, 0.6
    nce.AddObject()
    fov = nce.GetObjectAt(det + 1)
    fov.ChangeType(fov.GetObjectTypeSettings(Z.Editors.NCE.ObjectType.DetectorRectangle))
    fov.ZPosition = objs[-1]["z"] - 0.003
    cells = par_cells(Z, fov)
    for name, v in (("x half width", hw), ("y half width", hw), ("# x pixels", npx), ("# y pixels", npx)):
        set_par(cells, name, v, "fovea detector")
    trace()
    pitch = 2 * hw / npx
    sw = sx = sy = sxx = 0.0
    for q in range(npx * npx):
        f = nce.GetDetectorData(det + 1, q + 1, 0, 0.0)[1]
        if f:
            x, y = (q % npx + 0.5) * pitch - hw, (q // npx + 0.5) * pitch - hw
            sw, sx, sy, sxx = sw + f, sx + f * x, sy + f * y, sxx + f * (x * x + y * y)
    rms_ns = math.sqrt(max(0.0, sxx / sw - (sx / sw) ** 2 - (sy / sw) ** 2)) if sw else None

    # the sequential file's own spot
    S.LoadFile(str(ROOT / "formats" / "zemax" / ("%s.zmx" % m["id"])), False)
    W = S.SystemData.Wavelengths
    pw = next(i for i in range(1, W.NumberOfWavelengths + 1) if W.GetWavelength(i).IsPrimary)
    rms_seq = S.MFE.GetOperandValue(Z.Editors.MFE.MeritOperandType.RSCE, 10, pw, 0, 0, 0, 0, 0, 0)
    return dict(model=m["id"], retina_power=round(total, 4), expected=round(expect, 4), ratio=round(total / expect, 4),
                fovea_rms_um=round(1000 * rms_ns, 1) if rms_ns is not None else None,
                sequential_rms_um=round(1000 * rms_seq, 1), pixel_um=round(1000 * pitch, 1))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--check", action="store_true", help="after building each file, trace it and report")
    a = ap.parse_args(argv)
    ms = [m for m in F.all_models() if m["id"] != "paraxial-reduced-eye" and (not a.only or m["id"] in a.only)]
    Z, app = connect()
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        for m in ms[:1] if a.probe else ms:
            S = build(Z, app, m, probe=a.probe)
            if a.probe:
                break
            p = OUT / ("%s-ns.zmx" % m["id"])
            S.SaveAs(str(p))
            scrub_vers(p)
            p.with_suffix(".ZDA").unlink(missing_ok=True)    # OpticStudio's session file, not part of the model
            print("wrote", p.relative_to(ROOT), flush=True)
            if a.check:
                print("  check", check(Z, S, m), flush=True)
    finally:
        app.CloseApplication()


if __name__ == "__main__":
    main(sys.argv[1:])
