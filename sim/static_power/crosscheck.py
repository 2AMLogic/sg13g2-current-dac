"""Compare the one-cell reduction with all 1,023 cells instantiated, at two P endpoints."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from sim.static_power.run import HERE, checked_pdk, operating_point, prepare_netlists, write_csv

# The nominal point and the point with the largest local subtotal.
CASES = (("tt", 27, 1.20, 31.28050), ("ff", 27, 1.32, 31.90611))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new CSV file")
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
        for case in CASES:
            for explicit in (False, True):
                op = operating_point(work, template, case, "P", explicit)
                rows.append(dict(zip(("corner", "temp_c", "rail_v", "ref_ua"), case),
                                 array="explicit" if explicit else "reduced", **op))
    write_csv(args.output, rows)
    for reduced, full in zip(rows[::2], rows[1::2]):
        print(f"{reduced['corner']}: follower {full['follower_a'] - reduced['follower_a']:+.4g} A, "
              f"selected pin {full['p_v'] - reduced['p_v']:+.4g} V (explicit - reduced)")


if __name__ == "__main__":
    main()
