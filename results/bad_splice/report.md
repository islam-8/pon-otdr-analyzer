# OTDR acceptance audit: GPON-ODN-FTTH-Demo

**Verdict: FAIL** (2 FAIL, 0 WARN, 0 INFO)  
Wavelengths: 1310 nm, 1550 nm

## Findings

| Severity | Code | Where | Wavelength | Finding |
|---|---|---|---|---|
| FAIL | SPLICE_LOSS | 6,550 m (FEEDER +5,550 m) | 1310 nm | SPLICE-3: splice loss 0.85 dB exceeds 0.30 dB (design 0.07 dB) |
| FAIL | SPLICE_LOSS | 6,550 m (FEEDER +5,550 m) | 1550 nm | SPLICE-3: splice loss 0.85 dB exceeds 0.30 dB (design 0.07 dB) |

## Event table, 1310 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.24 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,847 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,550 | 0.07 | 0.85 | - | - | FAIL |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.1 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.1 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.55 | -58.0 | -58.1 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,096 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## Event table, 1550 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,848 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,550 | 0.07 | 0.85 | - | - | FAIL |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.0 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.47 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,101 | 0.09 | 0.08 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## ODN path-loss estimate

Class B+ limit; estimate = design loss plus measured deviations. Acceptance applies at the 1310/1490 nm operating wavelengths.

| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |
|---|---|---|---|---|---|---|
| 1310 nm | DIST-1 | 13.92 | 14.69 | 28 | 13.3 | PASS |
| 1310 nm | DIST-2 | 14.44 | 15.21 | 28 | 12.8 | PASS |
| 1310 nm | DIST-3 | 14.47 | 15.24 | 28 | 12.8 | PASS |
| 1310 nm | DIST-4 | 15.08 | 15.85 | 28 | 12.2 | PASS |
| 1310 nm | DIST-5 | 15.00 | 15.77 | 28 | 12.2 | PASS |
| 1550 nm | DIST-1 | 12.77 | 13.53 | 28 | 14.5 | PASS |
| 1550 nm | DIST-2 | 13.17 | 13.93 | 28 | 14.1 | PASS |
| 1550 nm | DIST-3 | 13.08 | 13.84 | 28 | 14.2 | PASS |
| 1550 nm | DIST-4 | 13.58 | 14.34 | 28 | 13.7 | PASS |
| 1550 nm | DIST-5 | 13.36 | 14.11 | 28 | 13.9 | PASS |

## Notes

* Distances are optical distances from the OTDR port. Uncertainty is 1 m + one sample + 0.034 % of the distance.
* Events in parallel PON branches are measured against the summed backscatter of all lit branches; the audit corrects them with the design's backscatter share.
* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.
