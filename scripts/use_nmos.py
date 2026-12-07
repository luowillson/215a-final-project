"""Use the imported NMOS data for an example gm/ID sizing calculation."""
from pathlib import Path

import numpy as np
from pygmid import Lookup

ROOT = Path(__file__).resolve().parents[1]
nmos = Lookup(str(ROOT / "data/lut/nmos.pkl"))

# L is in um, VDS covers 0.2 to 1 V, and VSB is assumed 0 ONLY.
bias = dict(L=0.36, VDS=1.0, VSB=0.0)
gm_id = 15.0        # 1/V; select within the characterized range
gm_required = 1e-3  # S; illustrative circuit requirement

vgs = float(np.asarray(nmos.look_upVGS(GM_ID=gm_id, **bias)).item())
# In ratio-versus-ratio lookup, GM_ID must be the FIRST keyword argument.
id_per_um = float(np.asarray(nmos.look_up("ID_W", GM_ID=gm_id, **bias)).item())
intrinsic_gain = float(np.asarray(nmos.look_up("GM_GDS", GM_ID=gm_id, **bias)).item())
cgg_per_um = float(np.asarray(nmos.look_up("CGG_W", GM_ID=gm_id, **bias)).item())

id_required = gm_required / gm_id
width_um = id_required / id_per_um

print("Raw OP table: confirm recorded body bias, corner and temperature.")
print(f"L = {bias['L']} um; VDS = {bias['VDS']} V; gm/ID = {gm_id} 1/V")
print(f"VGS = {vgs:.4f} V")
print(f"ID/W = {id_per_um * 1e6:.4f} uA/um")
print(f"Intrinsic gain gm/gds = {intrinsic_gain:.2f} V/V")
print(f"For gm = {gm_required * 1e3:g} mS: ID = {id_required * 1e6:.2f} uA, W = {width_um:.2f} um")
print(f"Estimated Cgg at that width = {cgg_per_um * width_um * 1e15:.2f} fF (linear width scaling)")
print("Verify the estimated W and full circuit in Spectre.")
