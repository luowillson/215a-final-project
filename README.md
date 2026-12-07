# TSMC180 gm/ID workflow

Use the existing `differential_amplifier` conda environment:

```bash
conda activate differential_amplifier
```

Dependencies are already installed. If needed, install them into that environment
with `python -m pip install -r requirements.txt`.

## Files

- `nmos_data/`: eight raw device-parameter CSVs with VGS sweeps for each L and Vd.
- `pmos_data/`: eight raw PMOS CSVs with VSG sweeps for each L and VSD magnitude.
- `config/nmos_raw.json`: source paths, device geometry and simulation conditions.
- `config/pmos_raw.json`: PMOS paths, sign convention and assumed simulation conditions.
- `scripts/import_cadence.py`: validate the CSV families and build a pygmid table.
- `scripts/use_nmos.py`: example gm/ID sizing calculation using the table.
- `scripts/analysis.ipynb`: editable ID/W lookup example using your conda environment.
- `data/lut/nmos.pkl`: generated lookup table; its metadata JSON records conditions and units.
- `data/lut/pmos.pkl`: generated PMOS table with positive current/bias magnitudes and signed capacitances.

## Rebuild and use the table

After replacing the exports or updating the configuration:

```bash
python scripts/import_cadence.py
python scripts/import_cadence.py --config config/pmos_raw.json
python scripts/use_nmos.py
```

In `scripts/analysis.ipynb`, the first cell only imports the dependencies and
loads `nmos` and `pmos`. Run subsequent lookup and analysis cells as needed;
your device settings and calculations remain in those separate cells.

The eight CSV files must use Cadence's adjacent X/Y column pairs, with a length
and drain-bias labels such as `(Vd=2.00e-01,L=1.80e-07)` in each header. Each
file must contain the complete L-by-Vd family on the same gate-voltage grid.
The NMOS headers also include `Vb`, configured as the positive reverse-body-bias
coordinate VSB=VS-VB. The PMOS headers use `Vb` for the positive reverse-body
bias VB-VS. All L/Vd/Vb combinations must be present for each device.
Source files remain unchanged. Duplicate/missing curves, mismatched grids and
identical drain-bias ID families are rejected before writing a table.
The importer also accepts quoted OS() expression headers, including Cadence's
unescaped internal quotation marks, after validating the recovered X/Y pairs.

The exports contain six lengths (0.18, 0.25, 0.36, 0.5, 0.75, 1.0 um), 201
gate-voltage points (0 to 2 V in 0.01 V steps), and five drain biases (0.2, 0.4,
0.6, 0.8, 1.0 V). The reported device is `nmos2v_mac`, with reference width
1 um. The configs record nominal corner and 27 C; confirm
the actual model section, body connection, temperature, fingers and multiplier
against the simulation setup. These conditions are not encoded in the CSVs.

## Direct pygmid use

Run Python from the project folder:

```python
from pygmid import Lookup

nmos = Lookup("data/lut/nmos.pkl")
bias = dict(L=0.36, VDS=0.6, VSB=0.0)
vgs = nmos.look_upVGS(GM_ID=15, **bias)
id_per_um = nmos.look_up("ID_W", GM_ID=15, **bias)
gain = nmos.look_up("GM_GDS", GM_ID=15, **bias)
cgg_per_um = nmos.look_up("CGG_W", GM_ID=15, **bias)

gm_required = 1e-3  # S; example requirement
id_required = gm_required / 15
width_um = id_required / id_per_um
```

For ratio-versus-ratio lookups, put `GM_ID` first in the keyword arguments.
L/W are in um, current is in A, conductances in S, and capacitances in F.
Consequently `ID_W` is A/um and `CGG_W` is F/um. Internal data arrays have axis
order `(L, VGS, VDS, VSB)`. NMOS shape is `(6, 201, 5, 6)` with VSB values
`0, 0.1, 0.2, 0.4, 0.6, 1.0` V. PMOS also has shape `(6, 201, 5, 6)`, with
body-bias magnitudes `0, 0.2, 0.4, 0.6, 0.8, 1.0` V.

Before replacing each device's old exports, its new zero-body slice was compared
against all eight original fields: all 48,240 raw values per device matched
exactly. Each metadata sidecar records its validation result.

Specify VDS within 0.2–1.0 V. Both devices support the API's positive reverse
body-bias coordinate VSB within 0–1 V. Stay within the characterized L and
VGS ranges; direct pygmid calls may extrapolate. Values between sampled lengths
and drain biases are interpolated; check interpolation against Spectre at the
actual circuit's operating point.

CGS and CGD retain the negative signs in the original Spectre exports. Check
the model's charge-derivative convention before treating them as positive
lumped capacitors. No noise data is included. Width scaling provides an initial
estimate; verify the actual geometry and complete circuit in Spectre.

Reference: [pygmid documentation](https://github.com/dreoilin/pygmid#usage).

## PMOS convention

The PMOS table contains the expanded `(6, 201, 5, 6)` bias grid. Load it with
`pmos = Lookup("data/lut/pmos.pkl")`. The PMOS notebook example is independent
of the NMOS cells and includes editable length, gm/ID and drain-bias settings.

For the PMOS API, `VGS` means positive **VSG**, `VDS` means positive **VSD**,
and `ID` means positive **|ID|**. The importer negates the exported negative
PMOS `id`; it preserves already-positive gm/gds and all capacitance signs.
Thus `pmos.look_up("ID_W", GM_ID=10, L=0.2, VDS=0.3, VSB=0)` returns positive
|ID|/W in A/um. `pmos.look_upVGS(...)` returns VSG: actual gate voltage is
`VS - VSG`, and actual drain voltage is `VS - VSD`.

For nonzero PMOS body bias, the API's positive VSB coordinate means VB-VS,
rather than VS-VB. Reference width 1 um, nominal corner,
and 27 C are assumed from the instructed setup. The PMOS model name is not in
the CSVs; record the actual PDK device name and confirm these conditions in
`config/pmos_raw.json` before relying on absolute width estimates.

## Simulated saturation voltage

Both tables include `VDSAT` in volts from the matching Spectre `vdsat`
exports. NMOS values are preserved; negative PMOS values are negated to store
a positive magnitude, matching the positive VSG/VSD convention. The importer
validates the VDSAT grid against all other operating-point families.

For a target gm/ID, first find the gate bias, then look up the voltage:

```python
bias = dict(L=0.36, VDS=0.6, VSB=0.0)
vgs = nmos.look_upVGS(GM_ID=10, **bias)
vdsat = nmos.look_up("VDSAT", VGS=vgs, **bias)
```

The VDSAT notebook cell reports interpolated VDSAT and drain-bias headroom for
both devices using the selected sizing settings. Rerun the first table-loading cell
after rebuilding tables so the kernel uses the new data.

## Drain capacitance

Both tables also include the raw exported `CDD` in farads, with its sign
preserved. The importer verifies its L/VGS/VDS coordinates against the other
fields. Use `CDD` for the simulated reference device and `CDD_W` for F/um:

```python
bias = dict(L=0.36, VDS=0.6, VSB=0.0)
gate_v = nmos.look_upVGS(GM_ID=10, **bias)
cdd_f = nmos.look_up("CDD", VGS=gate_v, **bias)
cdd_per_um = nmos.look_up("CDD_W", GM_ID=10, **bias)
```

The same calls work for `pmos` using positive VSG/VSD magnitudes.
CDD is the model's drain charge-derivative parameter; interpret it using the
model's capacitance convention. Both configs currently record reference W=1 um;
CDD/W is correct only if that matches the actual simulated total width.
# 215a-final-project
