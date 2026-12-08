# Downloads: every model in Python, Zemax OpticStudio and CODE V

> **Written by AI.** These files, and the script that generates them, were written by an AI
> assistant (Claude, by Anthropic) at Dan Gray's direction.

These files are **generated** from the tables in [`data/`](../data) by
[`scripts/make_formats.py`](../scripts/make_formats.py). Never edit them by hand: change the data,
then run `python3 scripts/make_formats.py`. `python3 -m unittest discover tests` reads every Zemax
and CODE V file back in and checks it against the data.

To download one file, open it on GitHub and use the download button, or fetch its raw address, e.g.
`https://raw.githubusercontent.com/OpticsDan/EveryEyeModel/main/formats/zemax/arizona-eye-0D.zmx`.

## What is here

| Model | Python / JSON | Zemax OpticStudio | CODE V |
|---|---|---|---|
| Paraxial (reduced) eye, 60 D | [json](json/paraxial-reduced-eye.json) | — | — |
| Le Grand, relaxed | [json](json/le-grand-relaxed.json) | [zmx](zemax/le-grand-relaxed.zmx) | [seq](codev/le-grand-relaxed.seq) |
| Le Grand, accommodated | [json](json/le-grand-accommodated.json) | [zmx](zemax/le-grand-accommodated.zmx) | [seq](codev/le-grand-accommodated.seq) |
| Arizona eye, 0 D | [json](json/arizona-eye-0D.json) | [zmx](zemax/arizona-eye-0D.zmx) | [seq](codev/arizona-eye-0D.seq) |
| Arizona eye, 2 D | [json](json/arizona-eye-2D.json) | [zmx](zemax/arizona-eye-2D.zmx) | [seq](codev/arizona-eye-2D.seq) |
| Arizona eye, 4 D | [json](json/arizona-eye-4D.json) | [zmx](zemax/arizona-eye-4D.zmx) | [seq](codev/arizona-eye-4D.seq) |
| Arizona eye, 6 D | [json](json/arizona-eye-6D.json) | [zmx](zemax/arizona-eye-6D.zmx) | [seq](codev/arizona-eye-6D.seq) |
| Escudero-Sanz and Navarro wide-angle eye | [json](json/escudero-sanz-navarro-wide-angle-eye.json) | [zmx](zemax/escudero-sanz-navarro-wide-angle-eye.zmx) | [seq](codev/escudero-sanz-navarro-wide-angle-eye.seq) |

The paraxial eye has no Zemax or CODE V file: it is one paraxial surface of focal length 16.667 mm
in either program.

## Python

[`python/everyeyemodel.py`](../python/everyeyemodel.py) is one file, standard library only. Copy it
next to your script:

```python
import everyeyemodel as eem
eem.names()                       # the model ids
m = eem.get("le-grand-relaxed")   # title, source, surfaces, stop_surface, notes
eem.arizona(3.5)                  # the Arizona eye at any accommodation, in dioptres
print(eem.to_csv(m))              # the prescription at its primary wavelength
```

Each surface carries `radius_mm`, `conic`, `thickness_mm` (to the next surface), `medium` and
`index`, a dictionary of the index after the surface keyed by wavelength in nanometres. The same
data, one model per file, is in [`json/`](json).

## Zemax OpticStudio (`.zmx`)

- Sequential files, written as OpticStudio writes them (UTF-16, Windows line endings). Open with
  File, Open.
- Object at infinity, field angles in degrees (0, 10 and 20; 0 to 60 for the wide-angle eye), real
  ray aiming.
- **The stop is at the iris (lens front surface)** and its aperture floats with it. Its
  semi-diameter is set to give a **4 mm entrance pupil** at the primary wavelength. Change the stop
  semi-diameter for another pupil.
- **Media are model glasses** (fixed nd and Vd):
  - Arizona: nd and Vd as published.
  - Wide-angle eye: OpticStudio's model glass cannot hold four arbitrary indices. nd and Vd come
    from a two-term Cauchy fit through the four published indices, within 2.6 × 10⁻⁴ of them.
    OpticStudio then applies its own dispersion model, so its indices at 458 and 633 nm will differ
    slightly from the paper. The CODE V file and the JSON carry the exact published indices.
  - Le Grand: the one published index. The model has no dispersion, so the Vd of 50 is only a
    placeholder; use a single wavelength.
- **Load-tested in OpticStudio 26.1 SP4 on 2026-11-21:** all seven files load, the entrance pupil
  reads 4.000 mm, and chief and marginal rays trace at every field with no errors or vignetting.
  Focal lengths match the table below. Record:
  [`opticstudio-load-test-2026-11-21.md`](opticstudio-load-test-2026-11-21.md).
- **Checking the focal length of an accommodated eye:** use EFLY from surface 1 to the last
  refracting surface. The EFFL operand reads long for an eye that is not focused at infinity
  (the accommodated Le Grand eye and the Arizona eye at 2, 4 and 6 D), because their paraxial
  focus for a distant object lies in front of the retina.

## Zemax OpticStudio, non-sequential (`zemax-ns/`)

For stray-light evaluation and for gauging retinal irradiance. One file per model,
`zemax-ns/<model>-ns.zmx` (the seven models with a sequential file), written through the OpticStudio API
by [`scripts/make_ns_zemax.py`](../scripts/make_ns_zemax.py) from the same data. **Needs OpticStudio
Professional or Premium** (Standard has no non-sequential mode).

The eye alone, cornea apex at the origin, light along +z, millimetres:

| # | Object | What it is |
|---|---|---|
| 1 | Source Ellipse | A collimated disc 5 mm across, 5 mm in front of the cornea, 1 W at the primary wavelength. **A placeholder: replace it with your instrument.** |
| 2 | Standard Lens | Cornea |
| 3 | Standard Lens | Aqueous, from the cornea's back face to the lens front |
| 4 | Annulus, `ABSORB` | Iris, at the lens front vertex; its hole gives a 4 mm entrance pupil (the sequential stop) |
| 5 | Standard Lens | Crystalline lens |
| 6 | Standard Lens | Vitreous; **its back face is the retina**: coating `I.98` and Lambertian scatter, so 2 % is scattered back toward the instrument and 98 % passes on |
| 7 | Detector Surface | On the retina sphere, 0.001 mm behind it: retinal irradiance (W/mm²), 100 radial × 36 angular zones |

- **Media** are model glasses with the same nd and Vd as the sequential files.
- **Every refracting face is uncoated**, so OpticStudio computes each face's Fresnel reflection:
  the cornea and lens reflections that matter for stray light.
- **Trace with polarisation on.** With it off, OpticStudio applies no Fresnel loss at the faces.
  For stray light, turn ray splitting on too, and keep the minimum relative intensity at 1e-6 or below
  so double reflections survive.
- **Clear apertures:** cornea and aqueous 5.5 mm, retina 11 mm (semi-diameters). The crystalline
  lens is 4.6 mm, except where its two faces would meet first: the accommodated Le Grand lens is
  4.53 mm, keeping a 0.05 mm edge.
- **Retinal reflectance of 2 %** is one value at one wavelength. Real fundus reflectance depends on
  wavelength and on the eye; change the coating on object 6's back face for another value.
- Saved files have the licence field of the `VERS` line reset to the neutral form the sequential
  files use.

**Checked on 2026-11-21 in OpticStudio 26.1 SP4** (`python scripts/make_ns_zemax.py --check`; no ray
splitting, polarisation on, 200,000 rays). Retinal power is the share of the source disc the 4 mm pupil
passes, less the cornea's Fresnel reflection and the retina's 2 %. The fovea spot is the RMS radius
on a flat 5 µm-pixel detector placed just in front of the retina, against the sequential file's RMS
spot radius (on axis, primary wavelength):

| Model | Retinal power / expected | Fovea RMS spot, NS | Sequential RMS spot |
|---|---|---|---|
| Le Grand, relaxed | 0.989 | 25.0 µm | 25.4 µm |
| Le Grand, accommodated | 1.005 | 191.4 µm | 194.2 µm |
| Arizona, 0 D | 0.984 | 13.9 µm | 8.1 µm |
| Arizona, 2 D | 0.998 | 52.1 µm | 48.8 µm |
| Arizona, 4 D | 1.002 | 90.4 µm | 87.4 µm |
| Arizona, 6 D | 1.003 | 126.2 µm | 123.3 µm |
| Wide-angle eye (543 nm) | 0.985 | 14.7 µm | 9.8 µm |

The accommodated eyes are focused near, so a distant source blurs on the retina, as it should. The
two smallest spots read about 5 µm larger in the non-sequential trace. That is near the 5 µm pixel,
and the retina's back-scattered light also crosses that detector. Neither of those has been ruled out
or confirmed.

**Not yet checked:** stray-light ghost levels (a ray-split trace), and anything off axis.

### Pictures

[`images/ns/`](../images/ns) holds four pictures per model, rendered by OpticStudio through its API by
[`scripts/make_ns_pictures.py`](../scripts/make_ns_pictures.py), and a
[contact sheet](../images/ns/contact_sheet.png) of all seven:

1. **`<model>_1_side.png`:** side view, 20 collimated rays focusing on the retina.
2. **`<model>_2_stray.png`:** the same with ray splitting on: the reflections leaving each face,
   cornea first, which is what stray-light work starts from.
3. **`<model>_3_shaded.png`:** a semi-transparent shaded view from the front, for orientation.
4. **`<model>_4_fovea.png`:** irradiance at the fovea (log scale) and the encircled power, from a flat
   1.2 mm detector with 5 µm pixels added in memory, 200,000 rays.

![Arizona eye, 0 D: side view](../images/ns/arizona-eye-0D_1_side.png)
![Arizona eye, 0 D: reflections with ray splitting on](../images/ns/arizona-eye-0D_2_stray.png)
![Arizona eye, 0 D: fovea irradiance and encircled power](../images/ns/arizona-eye-0D_4_fovea.png)

Fovea numbers for a 1 W collimated source over the 4 mm pupil, on axis
([`summary.json`](../images/ns/summary.json); peaks vary by a few per cent between runs):

| Model | RMS spot | 80 % of power within | Peak irradiance |
|---|---|---|---|
| Le Grand, relaxed | 25.0 µm | 35.9 µm | about 3,200 W/mm² |
| Le Grand, accommodated | 191 µm | 250 µm | about 4 W/mm² |
| Arizona, 0 D | 14.0 µm | 17.9 µm | about 6,500 W/mm² |
| Arizona, 2 D | 52.1 µm | 64.9 µm | about 48 W/mm² |
| Arizona, 4 D | 90.3 µm | 111 µm | about 16 W/mm² |
| Arizona, 6 D | 126 µm | 155 µm | about 10 W/mm² |
| Wide-angle eye (543 nm) | 14.7 µm | 15.8 µm | about 6,400 W/mm² |

The peaks of the two sharpest eyes are limited by the 5 µm pixels. The vitreous is drawn as a
cylinder capped by the retina: the Standard Lens object's flat edge, not anatomy; it does not change
the trace.

## CODE V (`.seq`)

- Run with `IN <file>.seq`. Each file starts a new lens (`LEN NEW`), sets a 4 mm entrance pupil
  (`EPD 4`), the wavelengths and field angles, and ends with `GO`.
- **Media are private glasses** (`PRV` … `END`) with an index at each model wavelength. The
  wide-angle eye's are the published indices exactly. Arizona's at 656.3 and 486.1 nm come from a
  two-term Cauchy fit through nd and Vd. Le Grand's are the single published index at every
  wavelength.
- The stop (`STO`) is on the lens front surface, and conic constants follow `CON` as `K`.
- **Not yet run in CODE V itself.** On 2026-11-21 all seven files were imported into OpticStudio 26.1
  through its bundled CODE V converter macro: every command was read as intended, every private
  glass kept its indices exactly, and focal lengths and the 4 mm pupil matched
  ([record](opticstudio-load-test-2026-11-21.md)). If one fails in CODE V, please open an issue with
  the error line.
- **Importing into OpticStudio:** the converter macro ("CodeV to OpticStudio Converter.zpl", 2019)
  works in 26.1 but warns about a missing `.zos` template and opens a Save As dialog; save as
  `.zmx`. Run it once per file. It writes each private glass as a table glass in your Glasscat
  folder.

## Checks run on every generation

- The Arizona formulas at A = 0 match `data/arizona-eye-0D.csv`.
- Paraxial power at the primary wavelength: Le Grand 59.94 D, Le Grand accommodated 67.68 D,
  Arizona 0 D 60.62 D, wide-angle eye 60.72 D at 543 nm. These agree with an independent ray tracer.
- The tests read each Zemax and CODE V file back and match every radius, conic, thickness and stop
  position to the data.
