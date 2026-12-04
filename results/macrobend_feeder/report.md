# OTDR acceptance audit: GPON-ODN-FTTH-Demo

**Verdict: FAIL** (1 FAIL, 0 WARN, 0 INFO)  
Wavelengths: 1310 nm, 1550 nm, 1625 nm

## Findings

| Severity | Code | Where | Wavelength | Finding |
|---|---|---|---|---|
| FAIL | MACROBEND | 5,600 m (FEEDER +4,600 m) | all | macrobend signature (1310 nm: 0.06 dB, 1550 nm: 0.55 dB, 1625 nm: 1.09 dB): loss grows with wavelength, a splice or connector would not; check cable routing and bend radius here |

## Event table, 1310 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,850 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,547 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.1 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,097 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |
| UNEXPECTED | - | 5,599 | - | 0.06 | - | - | WARN |

## Event table, 1550 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,852 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,548 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.0 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,103 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |
| UNEXPECTED | - | 5,600 | - | 0.55 | - | - | FAIL |

## Event table, 1625 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,849 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,547 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.0 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.27 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,099 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |
| UNEXPECTED | - | 5,600 | - | 1.09 | - | - | FAIL |

## ODN path-loss estimate

Class B+ limit; estimate = design loss plus measured deviations. Acceptance applies at the 1310/1490 nm operating wavelengths.

| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |
|---|---|---|---|---|---|---|
| 1310 nm | DIST-1 | 13.92 | 13.96 | 28 | 14.0 | PASS |
| 1310 nm | DIST-2 | 14.44 | 14.48 | 28 | 13.5 | PASS |
| 1310 nm | DIST-3 | 14.47 | 14.51 | 28 | 13.5 | PASS |
| 1310 nm | DIST-4 | 15.08 | 15.12 | 28 | 12.9 | PASS |
| 1310 nm | DIST-5 | 15.00 | 15.04 | 28 | 13.0 | PASS |
| 1550 nm | DIST-1 | 12.77 | 13.30 | 28 | 14.7 | PASS |
| 1550 nm | DIST-2 | 13.17 | 13.70 | 28 | 14.3 | PASS |
| 1550 nm | DIST-3 | 13.08 | 13.61 | 28 | 14.4 | PASS |
| 1550 nm | DIST-4 | 13.58 | 14.11 | 28 | 13.9 | PASS |
| 1550 nm | DIST-5 | 13.36 | 13.89 | 28 | 14.1 | PASS |
| 1625 nm | DIST-1 | 13.02 | 14.09 | 28 | 13.9 | PASS |
| 1625 nm | DIST-2 | 13.44 | 14.52 | 28 | 13.5 | PASS |
| 1625 nm | DIST-3 | 13.38 | 14.45 | 28 | 13.5 | PASS |
| 1625 nm | DIST-4 | 13.90 | 14.98 | 28 | 13.0 | PASS |
| 1625 nm | DIST-5 | 13.71 | 14.79 | 28 | 13.2 | PASS |

## Notes

* Distances are optical distances from the OTDR port. Uncertainty is 1 m + one sample + 0.034 % of the distance.
* Events in parallel PON branches are measured against the summed backscatter of all lit branches; the audit corrects them with the design's backscatter share.
* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.
