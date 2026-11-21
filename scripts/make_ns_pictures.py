"""Pictures of each non-sequential eye model (formats/zemax-ns), rendered by OpticStudio through its API.

Written by AI (Claude, by Anthropic) at Dan Gray's direction. Needs OpticStudio Professional or Premium:

    python scripts/make_ns_pictures.py                    every model
    python scripts/make_ns_pictures.py arizona-eye-0D     one model

The .zmx files are opened read-only and never saved. Per model, in images/ns/:
  <id>_1_side.png       NSC 3D layout, side view (y-z), 20 collimated rays focusing on the retina
  <id>_2_stray.png      the same with ray splitting and polarisation on: Fresnel reflections from each face
  <id>_3_shaded.png     NSC shaded model, front oblique, 50 % opacity
  <id>_4_fovea.png      irradiance at the fovea on a flat 1.2 mm detector (5 um pixels) added in memory, 200,000 rays
and contact_sheet.png with every model's side view and fovea map, and summary.json with the fovea numbers."""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_formats as F       # noqa: E402
import make_ns_zemax as M      # noqa: E402

D = str(M.ROOT / "images" / "ns")
os.makedirs(D, exist_ok=True)
MODELS = [m for m in F.all_models() if m["id"] != "paraxial-reduced-eye"]
if len(sys.argv) > 1:
    MODELS = [m for m in MODELS if m["id"] in sys.argv[1:]]
NPX, HW = 241, 0.6


def export(S, tool, name, ax, ay, az, split=False, **kw):
    t = getattr(S.Tools.Layouts, tool)()
    t.CameraViewpointAngleX, t.CameraViewpointAngleY, t.CameraViewpointAngleZ = ax, ay, az
    t.SplitNSCRays = split
    t.UsePolarization = split
    for k, v in kw.items():
        setattr(t, k, v)
    t.SaveImageAsFile = True
    t.OutputFileName = os.path.join(D, name)
    t.OutputPixelWidth, t.OutputPixelHeight = 1200, 675
    t.RunAndWaitForCompletion()
    ok = t.Succeeded
    t.Close()
    return ok


def fovea_grid(Z, S, m):
    objs = M.plan(m)
    det = len(objs)
    nce = S.NCE
    M.set_par(M.par_cells(Z, nce.GetObjectAt(1)), "# analysis rays", 200000, "source")
    nce.AddObject()
    fov = nce.GetObjectAt(det + 1)
    fov.ChangeType(fov.GetObjectTypeSettings(Z.Editors.NCE.ObjectType.DetectorRectangle))
    fov.ZPosition = objs[-1]["z"] - 0.003
    cells = M.par_cells(Z, fov)
    for name, v in (("x half width", HW), ("y half width", HW), ("# x pixels", NPX), ("# y pixels", NPX)):
        M.set_par(cells, name, v, "fovea detector")
    rt = S.Tools.OpenNSCRayTrace()
    rt.SplitNSCRays, rt.ScatterNSCRays, rt.UsePolarization, rt.IgnoreErrors, rt.SaveRays = False, True, True, True, False
    rt.ClearDetectors(0)
    rt.RunAndWaitForCompletion()
    rt.Close()
    g = np.array([nce.GetDetectorData(det + 1, q + 1, 0, 0.0)[1] for q in range(NPX * NPX)]).reshape(NPX, NPX)
    return g


def plot_fovea(g, m, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pitch = 2 * HW / NPX
    irr = g / (pitch * pitch)                       # W/mm^2 for a 1 W source
    x = (np.arange(NPX) + 0.5) * pitch - HW
    X, Y = np.meshgrid(x, x)
    w = g.sum()
    cx, cy = (g * X).sum() / w, (g * Y).sum() / w
    rms = math.sqrt(max(0.0, (g * ((X - cx) ** 2 + (Y - cy) ** 2)).sum() / w))
    r = np.hypot(X - cx, Y - cy).ravel()
    o = np.argsort(r)
    ee = np.cumsum(g.ravel()[o]) / w
    r80 = r[o][np.searchsorted(ee, 0.8)]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), gridspec_kw=dict(width_ratios=[1.1, 1]))
    vmax = irr.max()
    im = a1.imshow(np.log10(np.maximum(irr, vmax * 1e-4)), extent=[-HW * 1000, HW * 1000, -HW * 1000, HW * 1000],
                   origin="lower", cmap="inferno", vmin=math.log10(vmax * 1e-4), vmax=math.log10(vmax))
    lim = max(60.0, min(600.0, 4 * r80 * 1000))
    a1.set_xlim(-lim, lim), a1.set_ylim(-lim, lim)
    a1.set_xlabel("x on the retina (µm)"), a1.set_ylabel("y (µm)")
    a1.set_title("Irradiance at the fovea, log scale", fontsize=10)
    cb = fig.colorbar(im, ax=a1, fraction=0.046)
    cb.set_label("log10 W/mm² per W of source")
    a2.plot(r[o] * 1000, ee, color="#1f5fa8")
    a2.axhline(0.8, color="0.6", ls=":", lw=1)
    a2.set_xlim(0, lim), a2.set_ylim(0, 1.02)
    a2.set_xlabel("radius from the centroid (µm)"), a2.set_ylabel("share of the power on the detector")
    a2.set_title("Encircled power: RMS %.1f µm, 80 %% within %.1f µm" % (rms * 1000, r80 * 1000), fontsize=10)
    a2.grid(alpha=0.3)
    fig.suptitle("%s: collimated beam, 4 mm pupil, %.1f nm, on axis" % (m["title"], m["primary_nm"]), fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)
    return dict(rms_um=round(rms * 1000, 1), r80_um=round(float(r80) * 1000, 1), peak_W_mm2=round(float(vmax), 1),
                power_on_detector=round(float(w), 4))


def contact_sheet(summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg
    n = len(summary)
    fig, axs = plt.subplots(n, 2, figsize=(12, 2.6 * n), gridspec_kw=dict(width_ratios=[1.55, 1.25]))
    for row, (mid, s) in zip(np.atleast_2d(axs), summary.items()):
        for a, f in zip(row, ("%s_1_side.png" % mid, "%s_4_fovea.png" % mid)):
            a.imshow(mpimg.imread(os.path.join(D, f)))
            a.axis("off")
        row[0].set_title(s["title"], fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(D, "contact_sheet.png"), dpi=80)
    plt.close(fig)


def main():
    Z, app = M.connect()
    summary = {}
    try:
        S = app.PrimarySystem
        sh = S.Tools.Layouts.OpenNSCShadedModelExport()
        Op, Bg = type(sh.Opacity), type(sh.Background)
        sh.Close()
        for m in MODELS:
            S.LoadFile(str(M.OUT / ("%s-ns.zmx" % m["id"])), False)
            ok = [export(S, "OpenNSC3DLayoutExport", "%s_1_side.png" % m["id"], 0, 0, 0),
                  export(S, "OpenNSC3DLayoutExport", "%s_2_stray.png" % m["id"], 0, 0, 0, split=True),
                  export(S, "OpenNSCShadedModelExport", "%s_3_shaded.png" % m["id"], 25, 35, 0,
                         Opacity=Op.All50Percent, Background=Bg.White)]
            g = fovea_grid(Z, S, m)
            s = plot_fovea(g, m, os.path.join(D, "%s_4_fovea.png" % m["id"]))
            s.update(title=m["title"], exports_ok=ok)
            summary[m["id"]] = s
            print(m["id"], s, flush=True)
    finally:
        app.CloseApplication()
    json.dump(summary, open(os.path.join(D, "summary.json"), "w"), indent=1)
    contact_sheet(summary)


if __name__ == "__main__":
    main()
