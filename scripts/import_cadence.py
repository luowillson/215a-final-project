"""Convert Cadence raw operating-point families into a pygmid lookup table.

Paths in the JSON config are relative to the project root. Source CSVs are read
without modification. PMOS uses positive VSG/VSD and drain-current magnitudes;
signed capacitances are preserved as exported for both device types.
"""
import argparse
import csv
import json
from pathlib import Path
import pickle
import re

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def read_family(path, require_positive=True, expected_parameter=None, value_multiplier=1,
                body_bias_parameter=None, fixed_body_bias=0.0):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        header_line = stream.readline().strip()
        header = next(csv.reader([header_line]))
        values = np.array(list(csv.reader(stream)), dtype=float)
    # Some Cadence OS() exports wrap headings in quotes without escaping the
    # quotes inside the expression. Recover only the explicit field boundaries.
    if values.ndim == 2 and len(header) != values.shape[1] and header_line.startswith('"') and header_line.endswith('"'):
        recovered = header_line[1:-1].split('\",\"')
        if len(recovered) == values.shape[1] and all(s.endswith((" X", " Y")) for s in recovered):
            header = recovered
    if len(header) % 2 or values.ndim != 2 or values.shape[1] != len(header):
        raise ValueError(f"{path}: expected adjacent X/Y pairs with equal row counts.")
    coordinates = []
    for x_name, y_name in zip(header[::2], header[1::2]):
        if not x_name.endswith(" X") or y_name != x_name[:-2] + " Y":
            raise ValueError(f"{path}: mismatched X/Y headers.")
        if expected_parameter and not (f'"{expected_parameter}"' in x_name
                                      or re.search(rf':{re.escape(expected_parameter)}\s', x_name)):
            raise ValueError(f"{path}: header does not identify expected OP parameter {expected_parameter}.")
        length = re.search(r"(?:\(|,)\s*L=([^,)]+)", x_name)
        drain = re.search(r"(?:\(|,)\s*(?:Vd|VDS|vds)=([^,)]+)", x_name)
        if not length or not drain:
            raise ValueError(f"{path}: header must identify both L and Vd: {x_name}.")
        if body_bias_parameter:
            body = re.search(rf"(?:\(|,)\s*{re.escape(body_bias_parameter)}=([^,)]+)", x_name)
            if not body:
                raise ValueError(f"{path}: missing {body_bias_parameter} body-bias label.")
            body_value = float(body[1])
        else:
            if re.search(r"(?:\(|,)\s*(?:Vb|Vsb|VSB|Vbs)=", x_name):
                raise ValueError(f"{path}: configure body_bias_parameter before importing body-bias families.")
            body_value = fixed_body_bias
        # Cadence headers express L in meters; this project's pygmid tables use um.
        coordinates.append((round(float(length[1]) * 1e6, 12), round(float(drain[1]), 12), round(body_value, 12)))
    coordinates = np.array(coordinates)
    if not np.isfinite(values).all() or not np.isfinite(coordinates).all():
        raise ValueError(f"{path}: non-finite values.")
    if np.any(coordinates[:, 0] <= 0) or np.any(coordinates[:, 1] <= 0) or np.any(coordinates[:, 2] < 0):
        raise ValueError(f"{path}: L and Vd must be positive; reverse body-bias magnitude must be nonnegative.")
    if len(np.unique(coordinates, axis=0)) != len(coordinates):
        raise ValueError(f"{path}: duplicate (L,Vd,body bias) curve labels.")
    lengths, drains, bodies = (np.unique(coordinates[:, i]) for i in range(3))
    if len(lengths) * len(drains) * len(bodies) != len(coordinates):
        raise ValueError(f"{path}: incomplete L-by-Vd-by-body-bias grid.")
    x, y = values[:, ::2], values[:, 1::2] * value_multiplier
    if len(x) < 3 or not np.allclose(x, x[:, [0]], rtol=0, atol=1e-12):
        raise ValueError(f"{path}: each length must use the same VGS grid (at least 3 points).")
    if np.any(np.diff(x[:, 0]) <= 0) or np.any(x < 0):
        raise ValueError(f"{path}: need increasing nonnegative VGS.")
    if require_positive and np.any(y <= 0):
        raise ValueError(f"{path}: expected positive values.")
    grid = np.empty((len(lengths), len(x), len(drains), len(bodies)))
    for column, (length, drain, body) in enumerate(coordinates):
        grid[np.searchsorted(lengths, length), :, np.searchsorted(drains, drain), np.searchsorted(bodies, body)] = y[:, column]
    return (lengths, x[:, 0], drains, bodies), grid


def convert(config_path):
    config = json.loads(config_path.read_text())
    device_type = config["device_type"].lower()
    if device_type not in ("nmos", "pmos"):
        raise ValueError("device_type must be nmos or pmos.")
    for field in ("reference_width_um", "temperature_c"):
        if not np.isfinite(float(config[field])):
            raise ValueError(f"{field} must be finite.")
    fixed_body = float(config.get("vsb_v", 0.0))
    if config["reference_width_um"] <= 0 or not np.isfinite(fixed_body) or fixed_body < 0:
        raise ValueError("Need positive width and nonnegative VSB.")
    if config["temperature_c"] <= -273.15:
        raise ValueError("Invalid temperature.")
    sources = config["raw_files"]
    if set(sources) != {"ID", "GM", "GDS", "CGG", "CGS", "CGD", "VDSAT", "CDD"}:
        raise ValueError("raw_files must specify exactly ID, GM, GDS, CGG, CGS, CGD, VDSAT, CDD.")
    families = [read_family(ROOT / path, require_positive=key in {"ID", "GM", "GDS", "CGG", "VDSAT"},
                            expected_parameter=key.lower(),
                            body_bias_parameter=config.get("body_bias_parameter"), fixed_body_bias=fixed_body,
                            value_multiplier=-1 if device_type == "pmos" and key in {"ID", "VDSAT"} else 1)
                for key, path in sources.items()]
    axes = families[0][0]
    for other_axes, _ in families[1:]:
        if any(a.shape != b.shape or not np.allclose(a, b, rtol=0, atol=1e-12)
               for a, b in zip(axes, other_axes)):
            raise ValueError("CSV families have different L, VGS, VDS or VSB coordinates.")
    fields = {key: family[1] for key, family in zip(sources, families)}
    lengths, vgs, drains, bodies = axes
    if len(drains) > 1 and np.all(fields["ID"] == fields["ID"][:, :, [0], :]):
        raise ValueError("All VDS families have identical ID values; check that Vd drives the drain and the DC sweep drives VGS.")
    table = dict(L=lengths, VGS=vgs, VDS=drains,
                 VSB=bodies, W=np.array(config["reference_width_um"]),
                 TEMP=np.array(config["temperature_c"] + 273.15),
                 **fields)
    out = ROOT / config["output"]
    if out.suffix != ".pkl":
        raise ValueError("output must end in .pkl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pickle.dumps(table, protocol=4))
    metadata = dict(config, status="raw operating-point exports; confirm recorded bias conditions",
                    current_convention="ID=-raw_id (positive magnitude)" if device_type == "pmos" else "ID=raw_id",
                    bias_convention={"VGS": "VSG magnitude", "VDS": "VSD magnitude", "VSB": "VB-VS reverse body bias"}
                    if device_type == "pmos" else {"VGS": "VG-VS", "VDS": "VD-VS", "VSB": "VS-VB"},
                    length_unit="um", current_unit="A", conductance_unit="S",
                    voltage_unit="V",
                    vdsat_convention="VDSAT=-raw_vdsat (positive magnitude)" if device_type == "pmos" else "VDSAT=raw_vdsat",
                    capacitance_unit="F", capacitance_convention="Unmodified signed Spectre OP values",
                    axis_order=["L", "VGS", "VDS", "VSB"], grid_shape=list(table["ID"].shape),
                    lengths_um=lengths.tolist(), drain_biases_v=drains.tolist(),
                    body_biases_v=bodies.tolist(),
                    gate_bias_range_v=[float(vgs.min()), float(vgs.max())],
                    missing_data=["noise", "verified simulation conditions"])
    out.with_suffix(".metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Wrote {out.relative_to(ROOT)}; grid {table['ID'].shape}.")
    print("Units: L/W in um, ID in A, GM/GDS in S; ID_W lookup returns A/um.")
    print("Imported ID, GM, GDS, CGG, CGS, CGD, VDSAT, CDD. VDSAT is a positive magnitude in V.")
    print("Capacitance signs preserved; units F.")
    print("Confirm recorded body bias, temperature and corner before relying on the table.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/nmos_raw.json")
    args = parser.parse_args()
    try:
        convert(args.config)
    except (ValueError, OSError, KeyError, StopIteration) as exc:
        parser.exit(2, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
