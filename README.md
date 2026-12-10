# PON-OTDR Analyzer

[![CI](https://github.com/islam-8/pon-otdr-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/islam-8/pon-otdr-analyzer/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)

**Design-aware OTDR trace analysis, fault localisation and acceptance audit for GPON/FTTH optical distribution networks.**
A physics-based trace simulator, a blind event-analysis engine, a design-versus-measurement audit, a reproducible dataset and a
Monte-Carlo benchmark. Pure Python (NumPy + Matplotlib). Every artifact is plain text: JSON designs, CSV traces, Markdown reports.

```text
design.json + OTDR traces (one per wavelength)  ->  events, losses, reflectances, attenuation
                                                 ->  PASS / WARN / FAIL with located, explained findings
e.g.  FAIL  FIBRE_BREAK   probable fibre break in span DIST-3 at 10,299 m (1,899 m into the span);
                          DIST-3-end is not seen, 601 m beyond the break
```

---

## 1. Problem statement

An OTDR trace of a point-to-point link is easy to read. The trace of a **PON** is not:

* behind the splitter the instrument sees the **sum** of all parallel branches, so a splice in one branch is *diluted* and a
  connector reflection is measured against the wrong backscatter level;
* the splitter drop on the trace (`10 log N + excess - 5 log M`) is **not** the splitter's insertion loss;
* strong reflections **saturate** the receiver and leave a recovery tail (dead zone) that hides what follows;
* a macrobend and a splice both look like "a small loss event" unless two wavelengths are compared;
* the ODN has to be accepted against a loss budget (ITU-T G.984.2 classes), not just event by event.

Field engineers resolve this by hand, trace by trace. This project automates it end to end: it measures every event from the raw
samples **without being told where they are**, compares the result with the as-designed network using an exact PON forward model,
and reports what is wrong, where, and how sure it is.

## 2. What is in the box

| Component | What it does |
|---|---|
| `simulator.py` | Forward model of an OTDR: backscatter of a branching fibre tree, finite pulse, Fresnel/connector reflections, receiver saturation with overload tail, receiver bandwidth, heteroscedastic noise, wavelength-dependent attenuation and bend loss. |
| `analyzer.py` | Blind event detector and measurement engine: noise model, reflection edges, binary segmentation with weighted least-squares line fits (LSA), dead-zone detection, ramp-model position refinement, terminal-drop locator, reflectance recovery with saturation flag. |
| `audit.py` | Design-aware acceptance audit: clustering of unresolvable events, dynamic-programming alignment, per-element limit checks, PON backscatter-share correction, bend-vs-splice classification, break localisation, attenuation check, ODN path-loss budget. |
| `scenario.py`, `data/` | Reproducible test conditions as JSON: a reference GPON design, seven scenarios (healthy, macrobend, dirty connector, bad splice, fibre cut, degraded splitter, aged feeder) and the 16 traces they produce. |
| `scripts/benchmark.py` | Monte-Carlo benchmark on random links with exact ground truth (recall, false positives, position/loss/reflectance error). |
| `tests/` | 128 tests (`unittest`, no extra dependencies), including physics validation of the simulator against closed-form results. |

## 3. Architecture

```mermaid
flowchart LR
    subgraph IN["Inputs (plain text)"]
        D["design.json<br/>topology, events,<br/>splitter, terminations"]
        S["scenario.json<br/>faults + OTDR settings<br/>+ expected outcome"]
        T["OTDR traces (CSV)<br/>one per wavelength"]
    end
    D --> SIM
    S --> SIM["simulator.py<br/>physics forward model"]
    SIM -->|"synthetic traces"| T
    T --> AN["analyzer.py<br/>noise, peaks, segmentation,<br/>LSA fits, dead zones"]
    AN --> RES["AnalysisResult<br/>events + fibre sections"]
    D --> AU["audit.py<br/>cluster, align, check,<br/>bend vs splice, budget"]
    RES --> AU
    AU --> REP["AuditReport<br/>Markdown, JSON,<br/>exit code 0/1/2"]
    AN --> PL["plots.py"]
    AU --> PL
    PL --> FIG["annotated traces,<br/>bend signature, budget"]
    BM["scripts/benchmark.py<br/>random links, exact truth"] --> SIM
    BM --> AN
    BM --> STAT["recall, false positives,<br/>error statistics"]
    CLI["cli.py<br/>simulate, scenario, analyze,<br/>audit, demo"] -.-> SIM
    CLI -.-> AN
    CLI -.-> AU
```

## 4. Engineering theory

### 4.1 The trace and the pulse

```text
level_dB = 5 * log10(P / P_noise)            one-way display: x dB of fibre loss appears as x dB of drop
L_p      = c * W / (2 * n_g)                 spatial pulse length (1 us, n_g = 1.4682 -> 102 m)
BSC(W)   = BSC(1 us) + 10 * log10(W / 1 us)  backscatter coefficient grows with the pulse width (-81 dB at 1 us, 1550 nm)
H        = 5 * log10(1 + R / BSC)            height of a reflection peak over the local backscatter
DR       = DR_ref + 7.5*log10(W/1us) + 2.5*log10(t/60s) + d(lambda)    dynamic range: pulse width and averaging
```

The sample at distance `z` averages the backscatter of `[z - L_p, z]` (causal box filter). Consequences that the analyzer relies on:

* a loss that starts at `z_e` is a **ramp over `[z_e, z_e + L_p]`**, not a step: the event position is the *start* of the ramp;
* a reflection is a **rectangle** `[z_e, z_e + L_p]`; the reflectance is recovered as `R = BSC + 10 log10(10^(H/5) - 1)`;
* a clean fibre end is a ramp down to the noise floor: `z_end = z_cross - L_p * (1 - 10^(-D/5))` for a residual crossing of `D` dB;
* peaks above the receiver range clip at `DR + 14 dB` (simulator default) and decay with an exponential recovery tail: the reflectance
  of such a peak is only a **lower bound** and the following fibre is unusable until the tail has decayed.

### 4.2 Why PON traces need a design-aware audit

For a 1:N splitter with excess loss `EL` and `M` branches in view (branch loss `L_k = 10 log N + EL + offset_k`):

```text
splitter drop on the trace   = -5 * log10( sum_k 10^(-L_k/5) )  = 10 log N + EL - 5 log M    (identical branches)
share of branch b            s = P_b / P_total                        (exact forward model of the design)
event loss L inside branch b = -5 * log10( 1 - s * (1 - 10^(-L/5)) )  -> diluted: a 0.8 dB splice at s = 0.23 shows 0.2 dB
reflectance of a branch end  = R + 10 * log10(s)                      -> reads 3 to 7 dB too good behind a splitter
```

A 1:8 splitter with 5 branches in view therefore shows **6.7 dB** on the trace while its insertion loss is **10.2 dB**. The audit
uses the design to predict these values per distance, so measured numbers are compared like for like, and converted back to true
branch values (`undilute_loss_db`, `reflectance - 10 log10 s`) before limits are applied.

### 4.3 Bend or splice: the wavelength signature

A splice or connector loses the same at every wavelength. A macrobend loses much more at long wavelengths (the simulator models
`L(lambda) = L(1550) * 10^((lambda - 1550)/250)`, i.e. about twice as much at 1625 nm). The audit groups unexpected loss events
across wavelengths by position and flags a **macrobend** when the long-wavelength loss exceeds the short-wavelength loss by at least `max(0.10 dB, 30 % of it)`;
an event that is not visible at the lowest wavelength counts as "below detection" in that comparison.

## 5. Algorithms and design decisions

### 5.1 Analyzer pipeline

```mermaid
flowchart TD
    A["Trace + metadata"] --> B["Noise model<br/>per-sample sigma from rolling median of abs(dy),<br/>noise floor and usable range from the tail"]
    B --> C["Reflective events<br/>two-window rising-edge detector,<br/>half-height crossing in linear power,<br/>height, saturation, pre-edge guard"]
    C --> D["Segments between reflections<br/>dead zone ends where two consecutive<br/>local slopes agree and are plausible"]
    D --> E["Binary segmentation<br/>weighted LSA line fits on both sides,<br/>ramp excluded, t-statistic test"]
    E --> F["Ramp-model refinement<br/>maximum-likelihood event position"]
    F --> G["Measurement<br/>loss = difference of neighbouring lines at the event,<br/>reflectance, attenuation per section"]
    G --> H["Terminal drop<br/>residual crossing, ramp-corrected"]
    H --> I["AnalysisResult"]
```

### 5.2 Audit

1. **Cluster** design events closer than `1.5 L_p` (they cannot be told apart on a trace: connector + splitter in a cabinet).
2. **Align** clusters and measured events by minimum-cost monotonic dynamic programming; a missing or extra event never shifts the
   matching of its neighbours. A match costs `distance / tolerance`, a miss or an extra event costs 1.
3. **Check** every matched cluster against limits (splice, connector, reflectance by polish class, splitter tolerance, branch-end
   step), every missing cluster (`MISSING_EVENT`; steps too small to resolve, shown as `NOT RESOLVED` rows, and events beyond the usable
   range, `BEYOND_RANGE`, are not failures), every unexpected event.
4. **Localise**: a missing branch end plus an unexpected strong reflection inside the same span becomes a `FIBRE_BREAK` at that distance.
5. **Classify** unexpected losses across wavelengths (bend or splice), check fibre attenuation per wavelength, and estimate the ODN
   path loss per ONT (design plus measured deviations) against the ITU-T G.984.2 class limit.

Finding codes: `MISSING_EVENT`, `FIBRE_BREAK`, `UNEXPECTED_LOSS`, `MACROBEND`, `UNEXPECTED_REFLECTION`, `CONNECTOR_LOSS`, `SPLICE_LOSS`,
`REFLECTANCE`, `REFLECTANCE_DEGRADED`, `SATURATED` (info), `SPLITTER_LOSS`, `BRANCH_END_STEP`, `CLUSTER_LOSS`, `ATTENUATION`,
`ODN_BUDGET`, `BEYOND_RANGE` (info), `ANALYSIS_NOTE` (info). The CLI exit code is `0` for PASS, `1` for WARN, `2` for FAIL.

### 5.3 Decisions and trade-offs

* **Plain text everywhere.** JSON designs and scenarios, CSV traces, Markdown reports: reviewable in a pull request, no proprietary
  binaries. Each shipped trace header says `# simulated: true`.
* **Synthetic ground truth.** A physics simulator is the only way to know the exact answer for every event. It makes the benchmark and the
  tests quantitative (error in metres and dB), and the simulator itself is validated against closed-form results.
* **LSA with a t-test instead of derivative thresholds.** Straight-line fits on whole segments use all samples (sub-0.01 dB accuracy on
  long sections) and give an honest uncertainty; a model-mismatch floor (`systematic_sigma_db`) keeps the test from firing on noise-free data.
* **Empirical noise model.** Sample weights come from the data (rolling median of `|dy|`), so the engine adapts to any averaging time
  and instrument; the noise floor is read from the trace tail (or given with `--noise-floor`).
* **Dead zone by slope consistency, not by reference line.** A recovery tail and a ramp have a *changing* slope; clean backscatter has
  two consecutive local slopes that agree. This cannot be fooled by a real step further down the segment.
* **Unusable is better than wrong.** When no clean backscatter exists before the next event, the segment is dropped and the neighbouring
  loss is reported as unknown, never as a contaminated number.
* **Saturation is explicit.** A clipped peak is reported as `>= R`, and the audit treats it as a lower bound.
* **`unittest`, not pytest,** so the test suite needs nothing beyond NumPy and Matplotlib (pytest runs it unchanged).

### 5.4 What the benchmark caught while this was built

* **Biased reference slope.** The slope used for very short segments was a plain median of window slopes. At 2 us pulses almost every window
  contains an event, so it read 0.44 dB/km instead of 0.20 and every loss in the trace came out about 0.25 dB too small. Fixed by using only
  windows whose line fit is statistically clean (reduced chi-square test).
* **Swallowed splices and phantom steps.** A reference-line dead-zone criterion with a fixed search distance hid real splices behind a connector
  and fitted long overload tails as backscatter. Replaced by the slope-consistency test above. On the same 60 random traces recall went from 94 % to 100 %.
* **A change that did not help was reverted.** Dropping steps whose loss cannot be measured looked sensible; an A/B run on three seeds showed
  no fewer false positives (7 against 7) and lower recall, so it was removed.

## 6. Quick start

Requirements: Python 3.9 or newer, NumPy, Matplotlib. Verified locally on Python 3.12; the CI workflow runs 3.9 to 3.12.

```bash
cd pon-otdr-analyzer                                     # the repository root, after cloning or unzipping
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .                                         # installs numpy, matplotlib and the `ponotdr` command

ponotdr demo                       # audit all 7 shipped scenarios, self-check, write results/
python -m unittest discover -s tests -t . -v             # 128 tests, about 10 s
```

Run all commands from the repository root (the default data and result folders are relative to it). Without installing, set
`export PYTHONPATH=src` (PowerShell: `$env:PYTHONPATH = "src"`) and call `python -m ponotdr ...` instead of `ponotdr ...`.
A `Makefile` wraps the common jobs:

```bash
make test        # all tests
make dataset     # regenerate data/traces/*.csv from data/scenarios/*.json (byte-identical on the same NumPy)
make demo        # audit every scenario, write results/<scenario>/{report.md,report.json,*.png} and results/summary.md
make benchmark   # 400 random traces, write results/benchmark.json and results/benchmark.png
```

## 7. Usage

### Command line

```bash
# simulate one trace of a design (1 us pulse, 180 s averaging, 2 m sampling)
ponotdr simulate --design data/designs/gpon_odn.json --wavelength 1550 --pulse-ns 1000 --seed 7 --out trace.csv

# measure the events of a trace, optionally write JSON and an annotated plot
ponotdr analyze data/traces/baseline_1310nm.csv --json events.json --plot trace.png

# audit one trace per wavelength against the design (exit code 0 PASS / 1 WARN / 2 FAIL)
ponotdr audit --design data/designs/gpon_odn.json \
    --trace data/traces/macrobend_feeder_1310nm.csv \
    --trace data/traces/macrobend_feeder_1550nm.csv \
    --trace data/traces/macrobend_feeder_1625nm.csv \
    --report report.md --json report.json --plot-dir plots/ --odn-class B+

# regenerate the traces of one scenario
ponotdr scenario data/scenarios/fiber_cut_drop.json --out data/traces
```

### Python API

```python
from ponotdr import load_link, simulate_trace, analyze, audit, apply_modifications

design = load_link("data/designs/gpon_odn.json")
# the "as-built" network: the drop cable DIST-3 was cut 1.9 km after the splitter
as_built = apply_modifications(design, [{"op": "cut_span", "span": "DIST-3", "at_m": 1900.0}])
results = [analyze(simulate_trace(as_built, wl, 1000.0, seed=7)) for wl in (1310.0, 1550.0)]
report = audit(design, results)           # custom limits: from ponotdr import Limits; audit(design, results, Limits(splice_loss_max_db=0.2))
print(report.verdict, report.codes())     # FAIL ['FIBRE_BREAK', 'MISSING_EVENT']
```

### Using your own traces

`Trace.from_csv` reads a text file with `# key: value` metadata lines followed by `distance_m,level_db` rows. Required metadata:
`wavelength_nm`, `pulse_width_ns`. Optional: `group_index` (default 1.4682), `averaging_s`, `backscatter_db_1us`, `saturation_db`
(set it if your instrument's saturation level is known; otherwise saturated peaks are not flagged).

```text
# ponotdr-trace v1
# label: baseline 1310 nm
# wavelength_nm: 1310
# pulse_width_ns: 1000
# group_index: 1.46820
# averaging_s: 180
# backscatter_db_1us: -79
# saturation_db: 42.193
distance_m,level_db
```

The level axis must use the usual OTDR display convention (a one-way fibre loss of x dB is a drop of x dB; the vertical axis is
5 log10 of power). The trace should contain a noise-only tail; if it does not, the analyzer warns and skips terminal events, or you can
pass `--noise-floor`. Convert vendor exports (SOR, CSV) to this layout; `distance_m` is the optical distance from the OTDR port.

### Designs and scenarios

A design is a JSON tree of spans (`length_m`, `events` with `kind` splice/connector/bend/other, `loss_db`, `reflectance_db`,
optional `splitter` with `ratio`, `excess_loss_db`, `port_offsets_db`, `children`, `termination`). See
[`data/designs/gpon_odn.json`](data/designs/gpon_odn.json). A scenario lists `modifications` of that design (the hidden as-built
network), the `acquisitions` to simulate and the `expected` audit outcome. Operations: `add_event`, `set_event`, `cut_span`,
`set_attenuation`, `set_splitter`. See [`data/scenarios/`](data/scenarios).

## 8. Verified results

All numbers below were produced by the commands in section 6 on the repository as shipped.

### 8.1 Test suite

`python -m unittest discover -s tests -t .`: **128 tests, all passing, about 10 s.** They cover the physics relations, the file formats, the
network model and its PON forward model, the simulator against closed-form results (attenuation slope to 0.001 dB/km, splice step to
0.005 dB, reflection height to 0.06 dB, splitter drop to 0.01 dB), blind analysis of known links, the alignment algorithm, every
scenario's verdict and finding codes, the CLI exit codes, bit-level reproducibility of the dataset, the plots and a benchmark smoke test.

### 8.2 The seven scenarios

`ponotdr demo` audits the shipped CSV files and checks each outcome against what the scenario was designed to provoke:

| Scenario | Expected | Audit verdict | Finding codes (WARN and above) | Check |
|---|---|---|---|---|
| baseline | PASS | PASS | - | OK |
| macrobend_feeder | FAIL | FAIL | MACROBEND | OK |
| dirty_connector | FAIL | FAIL | CONNECTOR_LOSS, REFLECTANCE | OK |
| bad_splice | FAIL | FAIL | SPLICE_LOSS | OK |
| fiber_cut_drop | FAIL | FAIL | FIBRE_BREAK, MISSING_EVENT | OK |
| degraded_splitter | FAIL | FAIL | SPLITTER_LOSS | OK |
| aged_feeder | FAIL | FAIL | ATTENUATION | OK |

### 8.3 Example outputs

**Blind analysis of the healthy ODN at 1310 nm** (`ponotdr analyze data/traces/baseline_1310nm.csv`). The design has 14 resolvable events
(the FDH connector and the splitter merge into one); the three branch splices that appear as only 0.02 to 0.03 dB because they are
diluted inside parallel branches are physically not resolvable and are reported as such by the audit.

```text
baseline 1310 nm: 11 events, noise floor -0.73 dB, median attenuation 0.339 dB/km
 position [m]  kind        loss [dB]  refl [dB]  hint
      1,000.0  reflective      0.232      -58.0  connector or mechanical splice
      2,848.3  loss            0.062          -  fusion splice or bend
      4,700.0  reflective      0.253      -55.0  connector or mechanical splice
      6,550.3  loss            0.072          -  fusion splice or bend
      8,399.9  reflective      7.020      -57.1  connector or mechanical splice      <- FDH connector + 1:8 splitter
      9,200.0  reflective      0.475      -59.0  connector or mechanical splice      <- ONT-1 end (apparent R, 5 branches in view)
     10,049.9  reflective      0.540      -64.5  connector or mechanical splice
     10,899.9  reflective      0.868      -54.7  connector or mechanical splice
     11,699.9  reflective      1.254      -59.6  connector or mechanical splice
     12,100.8  loss            0.088          -  fusion splice or bend
     12,699.8  end                 -      -47.0  fibre end
```

Truth for comparison: connector at 1,000 / 4,700 m with 0.25 dB and -58 / -55 dB, splices at 2,850 / 6,550 / 12,100 m with 0.06 / 0.07 / 0.09 dB,
FDH connector plus splitter 7.02 dB (0.30 + 6.72), end of ONT-5 at 12,700 m with -47 dB.

**Audit findings** (excerpts of `results/<scenario>/report.md`):

| Scenario | Finding |
|---|---|
| fiber_cut_drop | `FIBRE_BREAK` probable fibre break in span DIST-3 at 10,299 m (1,899 m into the span); DIST-3-end is not seen, 601 m beyond the break (truth: cut at 1,900 m) |
| degraded_splitter | `SPLITTER_LOSS` FDH-IN + SPL-1: loss 10.02 dB vs design 7.02 dB (+3.00 dB); splitter insertion loss is about 13.2 dB vs 10.2 dB designed (truth: +3.00 dB) |
| macrobend_feeder | `MACROBEND` signature (1310 nm: 0.06 dB, 1550 nm: 0.55 dB, 1625 nm: 1.09 dB) at 5,600 m (FEEDER +4,600 m) (truth: 0.06 / 0.55 / 1.10 dB) |
| dirty_connector | `CONNECTOR_LOSS` CONN-MH2 1.39 dB vs 0.50 dB limit (truth 1.40 dB); `REFLECTANCE` at least -47.2 dB vs -55 dB limit (receiver saturated) |

**Figures** (generated into `results/`):

| | |
|---|---|
| ![Fibre cut](results/fiber_cut_drop/trace_1310nm.png) | Annotated trace of the fibre-cut scenario: fitted sections, events coloured by audit status, saturated break with its overload tail, residual of the model. |
| ![Bend signature](results/macrobend_feeder/bend_signature.png) | The same event at three wavelengths: identical ramp start and length, loss growing with wavelength. |
| ![ODN budget](results/baseline/odn_loss.png) | Estimated ODN path loss per ONT at 1310 nm against the class B+ limit. |

### 8.4 Monte-Carlo benchmark

`make benchmark` generates 400 random links (random trunk length, splices, connectors, optional 1:4 / 1:8 / 1:16 splitter with 2 to 4 drops,
pulse 500 / 1000 / 2000 ns, wavelength 1310 / 1550 / 1625 nm, random noise seed), analyses every trace blind and scores it against the exact
design. Seed 2026, 3,042 ground-truth events:

| Metric | Result |
|---|---|
| Detection recall (connectors, splices >= 0.15 dB, splitter clusters, branch/link ends) | **100 %** (3,042 of 3,042); per category all 100 % |
| False positives | 1 in 400 traces |
| Position error | median -0.11 m, 95th percentile **1.9 m** (largest 55 m: weak 0.15 to 0.22 dB splice steps next to a partly unusable segment, reported with unknown loss) |
| Loss error (all matched events) | median -0.001 dB, 95th percentile **0.019 dB**, largest 0.157 dB |
| Loss error by category, 95th percentile | splice 0.006 dB, splitter cluster 0.005 dB, branch end 0.005 dB, connector 0.032 dB |
| Reflectance error (unsaturated peaks, n = 1,890) | median -0.04 dB, 95th percentile **0.085 dB**; 279 saturated peaks are excluded and reported as lower bounds |
| Runtime | about 25 ms per trace including simulation |

Stability over independent seeds (400 traces each): seed 1 recall 99.97 % with 4 false positives, seed 2 99.97 % with 2, seed 3 99.94 % with 2.
Across the four seeds (2026, 1, 2, 3) the 95th-percentile position error is 1.9 to 2.0 m, the loss error 0.019 to 0.021 dB and the
reflectance error 0.085 to 0.093 dB. The largest single loss error over the four seeds is 0.355 dB.

![Benchmark](results/benchmark.png)

Test conditions that are stated, not hidden: events are at least `max(700 m, 5 L_p)` apart so they are resolvable; links whose worst path
loss would leave less than 8 dB above the noise floor are skipped (40 of 440 generated links), as an operator would pick a longer pulse.

## 9. Limitations (read before trusting a number)

* **All shipped traces are synthetic.** They come from the simulator in this repository and are marked `# simulated: true`. No field OTDR
  data is included and the analyzer has **not** been validated on field traces. Simulator and analyzer share one signal model, so the benchmark
  is an upper bound for field performance (real traces add fibre non-uniformity, ghosts, coherent noise and instrument artefacts).
* The simulator uses typical textbook values (G.652 attenuation and backscatter tables, a generic dynamic-range law), not a specific instrument.
* Splices in a branch that shares the trace with other branches are diluted and mostly invisible; events closer than about `1.5 L_p`
  merge; after a saturating reflection the fibre is unusable until the receiver has recovered (reported as unknown, never guessed).
* The ODN budget is an **estimate** (design plus measured deviations), indicative only; class limits apply at the 1310/1490 nm operating
  wavelengths, and the shipped scenarios measure 1310, 1550 and 1625 nm.
* Not implemented: bidirectional averaging of splice losses, merging of several pulse widths into one trace, ghost detection, Telcordia SOR
  parsing (convert to the CSV layout above), polarisation or coherent-noise models, in-service testing through ONT filters.
* Reflectance of a saturated peak, and any position of a loss step in a noisy far field with a long pulse, carry large uncertainty; the
  audit says so (`>=` values, `SATURATED`, tolerances) rather than hiding it.

## 10. Repository layout

```text
.
├── README.md  LICENSE  pyproject.toml  Makefile  .gitignore
├── .github/workflows/ci.yml          unit tests, scenario self-check and benchmark smoke test on Python 3.9 to 3.12
├── src/ponotdr/
│   ├── physics.py                    constants and closed-form OTDR relations
│   ├── trace.py                      Trace container, CSV format
│   ├── link.py                       network tree, expected events, PON backscatter-share model
│   ├── simulator.py                  physics-based trace simulator
│   ├── analyzer.py                   blind event detection and measurement
│   ├── audit.py                      design-aware acceptance audit
│   ├── scenario.py                   scenario files and modification operations
│   ├── plots.py                      annotated traces, bend signature, budget, benchmark figures
│   └── cli.py                        simulate | scenario | analyze | audit | demo
├── data/
│   ├── designs/gpon_odn.json         reference GPON ODN (7.4 km feeder, 1:8 splitter, 5 drops)
│   ├── scenarios/*.json              7 scenarios with declared expected outcomes
│   └── traces/*.csv                  16 simulated traces (about 2.2 MB)
├── scripts/                          generate_dataset.py, benchmark.py
├── tests/                            128 unittest tests
└── results/                          committed outputs: summary.md, per-scenario reports and plots, benchmark.json/png
```

## 11. License and references

MIT License, see [`LICENSE`](LICENSE).

* ITU-T G.984.2, *Gigabit-capable passive optical networks (G-PON): Physical Media Dependent (PMD) layer specification* (optical path loss classes, class B+ 13 to 28 dB).
* ITU-T G.652, *Characteristics of a single-mode optical fibre and cable*.
* IEC 61746-1, *Calibration of optical time-domain reflectometers (OTDR), Part 1: OTDR for single mode fibres*.
* Telcordia GR-196-CORE, *Generic requirements for optical time domain reflectometer (OTDR) type 1 equipment*.
