# Decoder regression

From the repository root on Ubuntu, install Icarus Verilog (11 or newer),
GNU Make, Python 3.11 or newer and its venv package. Then run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r verification/requirements.txt
make -C verification
```

The cocotb test compares the full 63-bit mask and four binary bits after every
rising edge. It sweeps all 1,024 inputs and drives 15 → 16 → 15 and
1023 → 0 → 1023 on consecutive edges. It changes the input while the clock is
high, checks the falling edge, and checks the next input before its rising
edge. Any changed bit or cycle misalignment fails the Make target.

The other CI job runs the PDK discovery and deck-composition tests from the
repository root with `python3 -m unittest discover -s sim/tests -v`. These use
temporary model files and Git tags. Both jobs can run without the analog
toolchain.
