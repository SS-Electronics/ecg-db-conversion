# Validation harness

The conversion service is only as trustworthy as its digitization backend's
accuracy on *your* real inputs (your device's printout, phone photos,
photocopies). The shipped `builtin` backend is synthetic by design, so a green
test suite does **not** mean the digitized millivolts are usable.

This harness measures that. After wiring in a real backend, do not promote its
output to a real dataset until this reports acceptable per-lead correlation on
representative pages.

## Inputs

A directory of paired samples:

```
samples/
  case01.png        # the ECG image (or .pdf)
  case01.csv        # ground-truth per-lead signal: columns I,II,...,V6 in mV
  case02.png
  case02.csv
  ...
```

Ground truth for synthetic cases can be produced by rendering known PTB-XL
signals to ECG paper images and saving the source per-lead arrays as the CSV.

## Run

```bash
pip install -e ".[dev]"
python validation/accuracy_harness.py --samples validation/samples --layout 4x3+rhythm
```

It prints a per-lead table of Pearson r and RMSE, the mean correlation, and exits
non-zero if the mean falls below `--min-correlation` (default 0.90) so it can gate
CI before you trust a backend swap.
