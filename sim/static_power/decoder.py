"""Map the registered RTL once, then evaluate the same cells at each LV library corner."""
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

LIBRARIES = {
    "typ": "sg13g2_stdcell_typ_1p20V_25C",
    "slow": "sg13g2_stdcell_slow_1p08V_125C",
    "fast": "sg13g2_stdcell_fast_1p32V_m40C",
}
RTL = Path(__file__).resolve().parents[2] / "rtl/thermometer_decoder.v"
MAP = """
read_liberty -lib typ.lib
read_verilog thermometer_decoder.v
synth -top thermometer_decoder -noabc
dfflibmap -liberty typ.lib
abc -exe yosys-abc -liberty typ.lib
hilomap -singleton -hicell sg13g2_tiehi L_HI
clean
check -mapped -assert
write_json decoder.json
write_verilog -noattr decoder_mapped.v
"""


def peak_leakages(path, counts):
    """Maximum listed static power per used cell, in the pinned Liberty format."""
    text = path.read_text()
    if not re.search(r'\bleakage_power_unit\s*:\s*"1pW"\s*;', text):
        raise ValueError(f"{path}: expected 1 pW leakage units")
    parts = re.split(r'\bcell\s*\(\s*(\w+)\s*\)\s*\{', text)
    cells = dict(zip(parts[1::2], parts[2::2], strict=True))
    peaks = {}
    for cell in counts:
        body = cells[cell]
        default, = re.findall(r'\bcell_leakage_power\s*:\s*([^;]+);', body)
        values = [float(default)]
        for state in re.findall(r'\bleakage_power\s*\(\s*\)\s*\{([^{}]+)\}', body):
            value, = re.findall(r'\bvalue\s*:\s*([^;]+);', state)
            values.append(float(value))
        peaks[cell] = max(values)
    return peaks


def characterize(work, lib_dir):
    (work / "typ.lib").symlink_to(lib_dir / (LIBRARIES["typ"] + ".lib"))
    (work / RTL.name).symlink_to(RTL)
    (work / "map.ys").write_text(MAP)
    subprocess.run(["yosys", "-Q", "-T", "-q", "map.ys"], cwd=work, check=True)
    module = json.loads((work / "decoder.json").read_text())["modules"]["thermometer_decoder"]
    counts = Counter(cell["type"] for cell in module["cells"].values())
    peaks = {key: peak_leakages(lib_dir / (name + ".lib"), counts)
             for key, name in LIBRARIES.items()}
    inventory = [
        dict(cell=cell, count=n, **{f"{key}_pw": values[cell] for key, values in peaks.items()})
        for cell, n in sorted(counts.items())
    ]
    totals_mw = {key: 1e-9 * sum(counts[c] * values[c] for c in counts)
                 for key, values in peaks.items()}
    return inventory, totals_mw


def estimate(corner, temp, rail, totals_mw):
    point = (corner, temp, rail)
    if point == ("ff", -40, 1.32):
        key, basis = "fast", "matched"
    elif point == ("ss", 125, 1.08):
        key, basis = "slow", "matched"
    elif point == ("tt", 27, 1.20):
        key, basis = "typ", "25C_proxy"
    else:
        key, basis = max(totals_mw, key=totals_mw.get), "max_library_proxy"
    return {"decoder_lib": key, "decoder_basis": basis, "decoder_mw": totals_mw[key]}
