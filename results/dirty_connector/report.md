# OTDR acceptance audit: GPON-ODN-FTTH-Demo

**Verdict: FAIL** (4 FAIL, 0 WARN, 0 INFO)  
Wavelengths: 1310 nm, 1550 nm

## Findings

| Severity | Code | Where | Wavelength | Finding |
|---|---|---|---|---|
| FAIL | CONNECTOR_LOSS | 4,700 m (FEEDER +3,700 m) | 1310 nm | CONN-MH2: connector loss 1.39 dB exceeds 0.50 dB (design 0.25 dB) |
| FAIL | REFLECTANCE | 4,700 m (FEEDER +3,700 m) | 1310 nm | CONN-MH2: reflectance at least -47.2 dB is worse than the -55 dB limit (design -55 dB) (receiver saturated, true value is higher) |
| FAIL | CONNECTOR_LOSS | 4,700 m (FEEDER +3,700 m) | 1550 nm | CONN-MH2: connector loss 1.38 dB exceeds 0.50 dB (design 0.25 dB) |
| FAIL | REFLECTANCE | 4,700 m (FEEDER +3,700 m) | 1550 nm | CONN-MH2: reflectance at least -50.5 dB is worse than the -55 dB limit (design -55 dB) (receiver saturated, true value is higher) |

## Event table, 1310 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,850 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 1.39 | -55.0 | >= -47.2 | FAIL |
| SPLICE-3 | 6,550 | 6,550 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.1 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.26 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,101 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## Event table, 1550 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.24 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,853 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 1.38 | -55.0 | >= -50.5 | FAIL |
| SPLICE-3 | 6,550 | 6,557 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.0 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.55 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.87 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,095 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## ODN path-loss estimate

Class B+ limit; estimate = design loss plus measured deviations. Acceptance applies at the 1310/1490 nm operating wavelengths.

| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |
|---|---|---|---|---|---|---|
| 1310 nm | DIST-1 | 13.92 | 15.04 | 28 | 13.0 | PASS |
| 1310 nm | DIST-2 | 14.44 | 15.56 | 28 | 12.4 | PASS |
| 1310 nm | DIST-3 | 14.47 | 15.58 | 28 | 12.4 | PASS |
| 1310 nm | DIST-4 | 15.08 | 16.20 | 28 | 11.8 | PASS |
| 1310 nm | DIST-5 | 15.00 | 16.11 | 28 | 11.9 | PASS |
| 1550 nm | DIST-1 | 12.77 | 13.89 | 28 | 14.1 | PASS |
| 1550 nm | DIST-2 | 13.17 | 14.29 | 28 | 13.7 | PASS |
| 1550 nm | DIST-3 | 13.08 | 14.20 | 28 | 13.8 | PASS |
| 1550 nm | DIST-4 | 13.58 | 14.70 | 28 | 13.3 | PASS |
| 1550 nm | DIST-5 | 13.36 | 14.47 | 28 | 13.5 | PASS |

## Notes

* Distances are optical distances from the OTDR port. Uncertainty is 1 m + one sample + 0.034 % of the distance.
* Events in parallel PON branches are measured against the summed backscatter of all lit branches; the audit corrects them with the design's backscatter share.
* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.
