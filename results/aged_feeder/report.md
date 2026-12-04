# OTDR acceptance audit: GPON-ODN-FTTH-Demo

**Verdict: FAIL** (2 FAIL, 0 WARN, 0 INFO)  
Wavelengths: 1310 nm, 1550 nm

## Findings

| Severity | Code | Where | Wavelength | Finding |
|---|---|---|---|---|
| FAIL | ATTENUATION | 2,019 m (FEEDER +1,019 m) | 1310 nm | 4 of 4 checked fibre section(s) exceed the 0.40 dB/km limit (1,192 to 8,356 m); worst 0.460 dB/km at 1,192 to 2,846 m |
| FAIL | ATTENUATION | 2,021 m (FEEDER +1,021 m) | 1550 nm | 4 of 4 checked fibre section(s) exceed the 0.26 dB/km limit (1,192 to 8,354 m); worst 0.271 dB/km at 1,192 to 2,850 m |

## Event table, 1310 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,849 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.1 | PASS |
| SPLICE-3 | 6,550 | 6,552 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.03 | -57.0 | -57.1 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.48 | -52.0 | -52.1 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.86 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,103 | 0.09 | 0.09 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## Event table, 1550 nm

| Design element | Expected [m] | Measured [m] | Exp. loss [dB] | Meas. loss [dB] | Exp. refl. [dB] | Meas. refl. [dB] | Status |
|---|---|---|---|---|---|---|---|
| ODF-OLT | 1,000 | 1,000 | 0.25 | 0.23 | -58.0 | -58.0 | PASS |
| SPLICE-1 | 2,850 | 2,851 | 0.06 | 0.06 | - | - | PASS |
| CONN-MH2 | 4,700 | 4,700 | 0.25 | 0.25 | -55.0 | -55.0 | PASS |
| SPLICE-3 | 6,550 | 6,549 | 0.07 | 0.07 | - | - | PASS |
| FDH-IN + SPL-1 | 8,400 | 8,400 | 7.02 | 7.02 | -57.0 | -57.0 | PASS |
| DIST-1-end | 9,200 | 9,200 | 0.49 | 0.47 | -52.0 | -52.0 | PASS |
| DIST-2-end | 10,050 | 10,050 | 0.56 | 0.54 | -58.0 | -58.0 | PASS |
| DIST-3-end | 10,900 | 10,900 | 0.90 | 0.87 | -50.0 | -50.0 | PASS |
| DIST-4-end | 11,700 | 11,700 | 1.27 | 1.25 | -56.0 | -56.0 | PASS |
| SPLICE-D5 | 12,100 | 12,100 | 0.09 | 0.08 | - | - | PASS |
| DIST-5-end | 12,700 | 12,700 | - | - | -47.0 | -47.0 | PASS |
| SPLICE-D2 | 9,600 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D3 | 10,400 | - | 0.02 | - | - | - | NOT RESOLVED |
| SPLICE-D4 | 11,300 | - | 0.03 | - | - | - | NOT RESOLVED |

## ODN path-loss estimate

Class B+ limit; estimate = design loss plus measured deviations. Acceptance applies at the 1310/1490 nm operating wavelengths.

| Wavelength | ONT | Design [dB] | Estimate [dB] | Class max [dB] | Margin [dB] | Status |
|---|---|---|---|---|---|---|
| 1310 nm | DIST-1 | 13.92 | 14.78 | 28 | 13.2 | PASS |
| 1310 nm | DIST-2 | 14.44 | 15.30 | 28 | 12.7 | PASS |
| 1310 nm | DIST-3 | 14.47 | 15.33 | 28 | 12.7 | PASS |
| 1310 nm | DIST-4 | 15.08 | 15.94 | 28 | 12.1 | PASS |
| 1310 nm | DIST-5 | 15.00 | 15.86 | 28 | 12.1 | PASS |
| 1550 nm | DIST-1 | 12.77 | 13.27 | 28 | 14.7 | PASS |
| 1550 nm | DIST-2 | 13.17 | 13.67 | 28 | 14.3 | PASS |
| 1550 nm | DIST-3 | 13.08 | 13.58 | 28 | 14.4 | PASS |
| 1550 nm | DIST-4 | 13.58 | 14.08 | 28 | 13.9 | PASS |
| 1550 nm | DIST-5 | 13.36 | 13.85 | 28 | 14.2 | PASS |

## Notes

* Distances are optical distances from the OTDR port. Uncertainty is 1 m + one sample + 0.034 % of the distance.
* Events in parallel PON branches are measured against the summed backscatter of all lit branches; the audit corrects them with the design's backscatter share.
* Reflectance marked `>=` is a lower bound: the receiver saturated on that peak.
