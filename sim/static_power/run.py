"""Reproduce the loaded endpoint and mapped decoder static-power ledger."""
import argparse
import csv
import json
import math
import platform
import subprocess
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

from sim.harness import toolchain
from sim.harness.pdk import find_pdk
from sim.harness.runner import ngspice_version, numeric_rows
from sim.static_power import decoder

bias = import_module("sim.bias-network.run")
HERE = Path(__file__).resolve().parent
EXPORT = HERE.parent / "bias-network/corners/20261231-040434-cb73ce5"
LOCAL_MW = 1.80
REF_MW = 0.043
# Same order as wrdata in endpoint.spice.in, following its scale column.
MEASUREMENTS = ("p_v", "m_v", "vbias_v", "vcas_v", "p_a", "m_a", "follower_a",
                "receiver_a", "follower_gate_a", "array_vbias_a", "array_vcas_a",
                "gp_a", "gm_a")


def prepare_netlists(work):
    (work / "lsb_cell.spice").symlink_to(EXPORT / "lsb_cell.spice")
    network = bias.open_loop_network((EXPORT / "bias_network.spice").read_text())
    (work / "bias.spice").write_text(network)


def operating_point(work, template, case, selection, explicit=False):
    """Solve one endpoint with one mirrored cell, or with every cell instantiated."""
    corner, temp, rail, ref = case
    # units scales the printed cell currents; extra mirrors the unbuilt gate loads.
    units, copies = (1, bias.UNITS) if explicit else (bias.UNITS, 1)
    cells = "\n".join(f"Xcell{i} p m gp gm source_gates cascode_gates 0 lsb_cell"
                      for i in range(copies))
    deck = template.format(corner=corner, temp=temp, rail=rail, ref=ref, selection=selection,
                           cells=cells,
                           units=units, extra=units - 1, r_unit=50 * units,
                           gp=rail if selection == "P" else 0, gm=rail if selection == "M" else 0)
    (work / "endpoint.spice").write_text(deck)
    output = work / "point.dat"
    output.unlink(missing_ok=True)
    result = subprocess.run(["ngspice", "-n", "-b", "endpoint.spice"], cwd=work,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    if (result.returncode or "DONE" not in result.stdout.splitlines() or
            any(bias.SIM_ERROR.search(line.strip()) for line in result.stdout.splitlines())):
        raise RuntimeError(f"{case} {selection}: {result.stdout}")
    (row,) = numeric_rows(output, 1 + len(MEASUREMENTS))
    op = dict(zip(MEASUREMENTS, row[1:], strict=True))
    for q in ("p", "m"):
        if abs(rail - op[q + "_v"] - 50 * op[q + "_a"]) > 1e-8:
            raise ValueError(f"{case} {selection}: {q} load equation failed")
    selected, other = (op["p_a"], op["m_a"]) if selection == "P" else (op["m_a"], op["p_a"])
    if selected <= abs(other):
        raise ValueError(f"{case} {selection}: output currents inconsistent with selection")
    if not 0 < op["vbias_v"] < op["vcas_v"] < rail:
        raise ValueError(f"{case} {selection}: invalid bias voltages")
    received = op["receiver_a"] + op["follower_gate_a"] + op["array_vcas_a"]
    if not math.isclose(received, ref * 1e-6, rel_tol=1e-7, abs_tol=1e-14):
        raise ValueError(f"{case} {selection}: IREF current balance failed")
    return op


def power(rail, ref_ua, selection, op, decoder_mw):
    """Supply-side power in mW. Receiver and off-leg are shares of metered branches."""
    off, high = {"P": ("m_a", "gp_a"), "M": ("p_a", "gm_a")}[selection]
    follower = 1e3 * rail * op["follower_a"]
    switch_gate = 1e3 * rail * op[high]
    local = follower + switch_gate + decoder_mw
    reference = 1e-3 * op["vcas_v"] * ref_ua
    return {
        "receiver_mw": 1e3 * op["vcas_v"] * op["receiver_a"],
        "reference_mw": reference,
        "reference_headroom_mw": REF_MW - reference,
        "follower_mw": follower,
        "switch_gate_mw": switch_gate,
        "deselected_pullup_mw": 1e3 * rail * op[off],
        "pullups_mw": 1e3 * rail * (op["p_a"] + op["m_a"]),
        "local_mw": local,
        "local_headroom_mw": LOCAL_MW - local,
    }


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def checked_pdk():
    """The selected PDK, after it and the tools match the nominal bias record."""
    pdk = find_pdk()
    provenance = json.loads((EXPORT / "provenance.json").read_text())
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=pdk.path, text=True).strip()
    if revision != provenance["pdk_commit"]:
        raise ValueError(f"PDK differs from the nominal bias record: {revision}")
    drifts = toolchain.check(pdk.version, ngspice_version(), platform.python_version())
    if drifts:
        raise ValueError("\n".join(str(drift) for drift in drifts))
    return pdk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the evidence tables and mapped netlist")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"{args.output} already exists")
    pdk = checked_pdk()

    template = (HERE / "endpoint.spice.in").read_text()
    rows = []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent.resolve()) as directory:
        work = Path(directory)
        (work / "tech").symlink_to(pdk.path / "libs.tech/ngspice")
        prepare_netlists(work)
        inventory, totals = decoder.characterize(work, pdk.path / "libs.ref/sg13g2_stdcell/lib")
        for case in bias.cases():
            corner, temp, rail, ref = case
            logic = decoder.estimate(corner, temp, rail, totals)
            for selection in ("P", "M"):
                op = operating_point(work, template, case, selection)
                terms = power(rail, ref, selection, op, logic["decoder_mw"])
                rows.append(dict(zip(bias.CASE_FIELDS, case, strict=True), selection=selection,
                                 **op, **logic, **terms))
        record = work / "record"
        record.mkdir()
        write_csv(record / "decoder.csv", inventory)
        (work / "decoder_mapped.v").rename(record / "decoder_mapped.v")
        write_csv(record / "endpoints.csv", rows)
        record.rename(args.output)
    for field in ("local_mw", "reference_mw"):
        peak = max(rows, key=lambda row: row[field])
        print(f"{field} maximum {peak[field]:.9f} mW at "
              f"{tuple(peak[k] for k in (*bias.CASE_FIELDS, 'selection'))}")


if __name__ == "__main__":
    main()
