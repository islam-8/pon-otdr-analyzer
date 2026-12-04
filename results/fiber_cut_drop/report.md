# OTDR acceptance audit: GPON-ODN-FTTH-Demo

**Verdict: FAIL** (4 FAIL, 0 WARN, 0 INFO)  
Wavelengths: 1310 nm, 1550 nm

## Findings

| Severity | Code | Where | Wavelength | Finding |
|---|---|---|---|---|
| FAIL | FIBRE_BREAK | 10,299 m (DIST-3 +1,899 m / DIST-4 +1,899 m / DIST-5 +1,899 m) | 1310 nm | probable fibre break in span DIST-3 at 10,299 m (1,899 m into the span); DIST-3-end is not seen, 601 m beyond the break |
| FAIL | FIBRE_BREAK | 10,299 m (DIST-3 +1,899 m / DIST-4 +1,899 m / DIST-5 +1,899 m) | 1550 nm | probable fibre break in span DIST-3 at 10,299 m (1,899 m into the span); DIST-3-end is not seen, 601 m beyond the break |
| FAIL | MISSING_EVENT | 10,900 m (DIST-3 +2,500 m / DIST-4 +2,500 m / DIST-5 +2,500 m) | 1310 nm | expected DIST-3-end not found on the trace |
| FAIL | MISSING_EVENT | 10,900 m (DIST-3 +2,500 m / DIST-4 +2,500 m / DIST-5 +2,500 m) | 1550 nm | expected DIST-3-end not found on the trace |

## Event table, 1310 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.24 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,851 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,548 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.1 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.47 | -52.0 | -52.1 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | - | -58.0 | -58.1 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.24 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,094 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| DIST-3-end | 10,900 | - | 0.90 | - | -50.0 | - | MISSING |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |
| BREAK in DIST-3 | - | 10,299 | - | - | - | >= -26.6 | FAIL |

## Event table, 1550 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,849 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,550 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.0 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | - | -58.0 | -58.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.24 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,101 | 0.09 | 0.08 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| DIST-3-end | 10,900 | - | 0.90 | - | -50.0 | - | MISSING |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |
| BREAK in DIST-3 | - | 10,299 | - | - | - | >= -31.5 | FAIL |

## ODN path-loss estimate

Class B+ limit; estimate = design loss plus measured deviations. Acceptance applies at the 1310/1490 nm operating wavelengths.

| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |
|---|---|---|---|---|---|---|
| 1310 nm | DIST-1 | 13.92 | 13.90 | 28 | 14.1 | PASS |
| 1310 nm | DIST-2 | 14.44 | 14.42 | 28 | 13.6 | PASS |
| 1310 nm | DIST-3 | 14.47 | 14.45 | 28 | 13.5 | PASS |
| 1310 nm | DIST-4 | 15.08 | 15.06 | 28 | 12.9 | PASS |
| 1310 nm | DIST-5 | 15.00 | 14.98 | 28 | 13.0 | PASS |
| 1550 nm | DIST-1 | 12.77 | 12.75 | 28 | 15.2 | PASS |
| 1550 nm | DIST-2 | 13.17 | 13.15 | 28 | 14.8 | PASS |
| 1550 nm | DIST-3 | 13.08 | 13.06 | 28 | 14.9 | PASS |
| 1550 nm | DIST-4 | 13.58 | 13.56 | 28 | 14.4 | PASS |
| 1550 nm | DIST-5 | 13.36 | 13.34 | 28 | 14.7 | PASS |

## Notes

* Distances are optical distances from the OTDR port. Uncertainty is 1 m + one sample + 0.034 % of the distance.
* Events in parallel PON branches are measured against the summed backscatter of all lit branches; the audit corrects them with the design's backscatter share.
* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.
