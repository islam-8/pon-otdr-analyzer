# OTDR acceptance audit: GPON-ODN-FTTH-Demo

**Verdict: FAIL** (2 FAIL, 0 WARN, 0 INFO)  
Wavelengths: 1310 nm, 1550 nm

## Findings

| Severity | Code | Where | Wavelength | Finding |
|---|---|---|---|---|
| FAIL | SPLITTER_LOSS | 8,400 m (FEEDER +7,400 m) | 1550 nm | FDH-IN + SPL-1: loss 10.02 dB vs design 7.02 dB (+3.00 dB); splitter insertion loss is about 13.2 dB vs 10.2 dB designed |
| FAIL | SPLITTER_LOSS | 8,400 m (FEEDER +7,400 m) | 1310 nm | FDH-IN + SPL-1: loss 10.02 dB vs design 7.02 dB (+3.00 dB); splitter insertion loss is about 13.2 dB vs 10.2 dB designed |

## Event table, 1310 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.24 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,848 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,551 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 10.02 | -57.0 | -57.1 | FAIL |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.1 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | - | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,152 | 0.09 | - | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.1 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## Event table, 1550 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,850 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,550 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 10.02 | -57.0 | -57.0 | FAIL |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.55 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.87 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,098 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## ODN path-loss estimate

Class B+ limit; estimate = design loss plus measured deviations. Acceptance applies at the 1310/1490 nm operating wavelengths.

| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |
|---|---|---|---|---|---|---|
| 1310 nm | DIST-1 | 13.92 | 16.91 | 28 | 11.1 | PASS |
| 1310 nm | DIST-2 | 14.44 | 17.43 | 28 | 10.6 | PASS |
| 1310 nm | DIST-3 | 14.47 | 17.46 | 28 | 10.5 | PASS |
| 1310 nm | DIST-4 | 15.08 | 18.07 | 28 | 9.9 | PASS |
| 1310 nm | DIST-5 | 15.00 | 17.99 | 28 | 10.0 | PASS |
| 1550 nm | DIST-1 | 12.77 | 15.75 | 28 | 12.2 | PASS |
| 1550 nm | DIST-2 | 13.17 | 16.15 | 28 | 11.8 | PASS |
| 1550 nm | DIST-3 | 13.08 | 16.06 | 28 | 11.9 | PASS |
| 1550 nm | DIST-4 | 13.58 | 16.56 | 28 | 11.4 | PASS |
| 1550 nm | DIST-5 | 13.36 | 16.34 | 28 | 11.7 | PASS |

## Notes

* Distances are optical distances from the OTDR port. Uncertainty is 1 m + one sample + 0.034 % of the distance.
* Events in parallel PON branches are measured against the summed backscatter of all lit branches; the audit corrects them with the design's backscatter share.
* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.
