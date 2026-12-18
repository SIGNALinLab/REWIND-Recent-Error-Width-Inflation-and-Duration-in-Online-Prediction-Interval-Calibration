# Controlled experiments with complete state records

Frozen analysis plan for the REWIND article (Mathematics). Written on 17 December 2026,
before any run with the frozen seeds. The plan and the program are fixed by the
fingerprints in Section 9. The frozen run is made once.

## 1. Why these experiments

The article proves its statements for a tracker whose profile (active window and age
weights) is held fixed. The field archives cannot test them: they do not hold the active
score pools, the tracker profiles, or the ACI level and buffer. The article says so.

These experiments run the study's own PACE and ACI routines on synthetic score streams
and record the complete internal state at every issue. They answer three questions.

1. Do the exact statements (selection by upper-group weight, the duration ceiling, the ACI
   rank rule, the ACI response to a shift) hold at every tracker and every issue of the
   complete adaptive algorithms?
2. Do the initial-profile probabilities printed in Table 1 agree with the implemented
   initialization?
3. How well do predictions from a profile held fixed describe the adaptive algorithm
   (fitness selection, replacement, coverage correction), and how large and how long are
   the effects of recent extreme scores on PACE and on ACI?

Questions 1 and 2 have a right answer fixed in advance. Question 3 is descriptive.

## 2. Materials

- Package: REWIND_Recent_Error_Width_Inflation_Duration, file-list SHA-256
  `2d0fc72b0736a3094f281d21ad2a72435f569955eeccdbb6f05c19301e579c56`.
- PACE routine, unmodified: `source_code/interval_calibration/pace_tracker.py`
  (`pace_intervals`), SHA-256 `6996bc75f05fc55185cc091ab3c0cececfbcc1f5ac9ce59c9ba7d9eb57e4485c`.
- ACI routine, unmodified: `source_code/interval_calibration/german_matched_calibrators.py`
  (`aci`), SHA-256 `a47dbb49385e1a365f14f9920d2d8cca2b8ddd3f1a63a3dedd9194246cad378c`.
- Printed initial-profile values: `reference_results/front_table.csv`,
  SHA-256 `e5231f6df7af89416444263f045606c8e004adc8ea23ae96b0b92e6fcc1c86cf`.
- Runtime: the Level A interpreter (CPython 3.12) and the locked numpy 2.3.5 wheel
  (SHA-256 `86945f2ee6d10cdfd67bcb4069c1662dd711f7e2a4343db5cecec06b87cf31aa`) from the
  software folder whose index has SHA-256
  `85c92aaff4f52e6e257b41de48138ca75720e7d79915c68972577cf9bfc3b989`.
- Program: `controlled_experiments.py` (fingerprint in Section 9).

The program contains copies of the two routines that also record their state. Lines that
only record are marked. Every interval issued by a copy must equal the interval issued by
the unmodified routine on the same input (Section 6, statement X1).

## 3. Streams

A stream is a sequence of nonnegative standardized scores. The routines receive center 0,
scale 1 and the score as the target, so the score they compute is the given score. Issue
times are 0, 1, 2, ... and the lead is 0.5, so each label is released at the next issue
and one label is released per issue.

- Score laws: (a) `half_normal`, the absolute value of a standard normal variable;
  (b) `pareto2`, 1/sqrt(1 - U) with U uniform on [0, 1), which has survival x^-2 for x >= 1.
- History: 150 scores before the first issue, so every PACE window and the ACI buffer
  start full.
- Intervention issue: tau = 600 + (s mod 15) for stream s, so the intervention falls at
  every phase of the 15-release replacement cycle equally often.
- Length: tau + 64 issues.
- Frozen streams: s = 0, ..., 1999 for each law (4,000 streams). Scores come from numpy's
  default generator seeded with SeedSequence([20261217, law index, s]), law index 0 for
  half_normal and 1 for pareto2. The PACE seed of stream s is 5,000,000 + s.
- Five arms per stream share the history, the scores before tau, and the PACE seed:
  - control: no change;
  - block k, for k = 1, 2, 3: the scores at issues tau, ..., tau + k - 1 are replaced by
    1,000,000 (an injected block of k neighbouring extreme scores);
  - shift: every score from issue tau on is replaced by 1,000,000 x (1 + score)
    (a separated upward shift).

The value 1,000,000 only has to exceed every other score. Selection depends on ranks, so
no reported quantity depends on this value except where stated.

## 4. Quantities

For a tracker with active count n and age weights w_0 >= w_1 >= ... (age 0 newest),
S_r is the weight of the newest r scores, p = 0.8 and q = 1 - p as stored in binary.

- **Breakdown count** K: the least r with S_r >= q S_n.
- **K\***: the least K among the five trackers the algorithm selects at that issue.
- **Tagged scores**: the injected scores, or all scores after the shift.
- **Selected source**: the score a tracker's strict weighted quantile returns.
- **Offset** d (block arms): issue minus (tau + k). At offset 0 the whole block has been
  released and its newest member has age 0. At offset d that member has age d.
- **PACE uses the block** at an issue: at least one of the five selected trackers has a
  tagged selected source. **Last offset**: the largest d >= 0 at which this holds.
- **Fixed-profile prediction**: computed from the state at issue tau, which is identical
  in all five arms, as if nothing but the scores changed afterwards.
  - Block k is predicted to be used if some selected tracker has K <= k.
  - Predicted last offset: the largest age b, over those trackers, at which a block of k
    neighbours (intact, or partly evicted from the active window) still has weight
    >= q S_n (Corollary 3).
  - Shift: PACE is predicted to first use a tagged score at release K\*.
- **ACI first use** after the shift: the first release r at which the ACI radius is a
  tagged score. Predicted from the level a at issue tau: the least r >= 1 with
  r > (a - 0.004 r) x 99 (Corollary 6 with one miss per release).
- **Width ratio**: width in a block arm divided by the control width of the same stream
  at the same issue.

## 5. Experiment 1: initial profiles (Table 1)

For 100,000 PACE seeds (4,000,000 to 4,099,999) the program draws the 30 windows and
decays exactly as `pace_intervals` does, with full windows, and computes K for each
tracker. For k = 1, 2, 3 it reports

- the share of the 3,000,000 trackers with K <= k, against the printed expected share;
- the share of seeds in which one of the first five trackers has K <= k, against the
  printed probability.

Each of the six comparisons is **consistent** if the observed share lies within 3.2905
binomial standard errors of the printed value (two-sided 0.001), with the standard error
computed from the printed value.

## 6. Experiments 2 and 3: exact statements

These must hold without exception. They are checked at every recorded issue (from tau to
the end of each stream) and for all 30 trackers, not only the selected five.

- **X1 Identical intervals.** In every arm of every stream, the recording copies return
  exactly the intervals of the unmodified routines (bitwise equality of all endpoints).
- **X2 Separation.** At every recorded issue every tagged score in the latest 150 exceeds
  every other score there.
- **X3 Selection by weight (Theorem 1).** A tracker's selected source is tagged exactly
  when the tagged weight in its active window is >= q times its active weight. The two
  sides are compared in double precision. If they differ by less than 1e-9 relative to the
  active weight, the case is a **boundary case**: the rule is then evaluated in exact
  rational arithmetic on the stored binary weights, and agreement or disagreement with the
  floating-point implementation is counted separately. A disagreement in a boundary case is
  a floating-point exception of the kind the article's Appendix B describes, not a failure
  of the statement.
- **X4 Duration ceiling (Lemma 4).** No tracker, and no ensemble, uses a block of size k
  at an offset larger than 4k.
- **X5 ACI rank rule (Corollary 6).** With m scores in the buffer and level a in (0, 1),
  the ACI radius is a tagged score exactly when the number of tagged scores in the buffer
  exceeds a (m - 1). A difference below 1e-9 is a boundary case and is counted separately.
- **X6 ACI response.** In every stream, the first use of a tagged score after the shift
  occurs at the predicted release of Section 4.

`EXACT STATEMENTS HOLD` is printed only if X1, X2, X4 and X6 hold in every stream and X3
and X5 have no mismatch outside boundary cases.

## 7. Experiments 2 and 3: descriptive quantities

Reported separately for the two score laws, over the 2,000 streams of each.

**Adapted state at tau.** The distribution of K\*; the shares of streams with K\* <= 1, 2, 3;
the share of all trackers with K <= 1, 2, 3; at issues 0, 15, 30, 60, 120, 240 and 480 of
the control arm, the shares of streams with K\* <= 1, 2, 3 and the share of trackers with
K = 1; the mean decay and the median active count of the
selected five and of all 30 trackers; the median ACI level and PACE correction.

**Experiment 2, block arms, k = 1, 2, 3.**
- Share of streams in which PACE ever uses the block; share predicted by the fixed
  profile; share of streams in which prediction and outcome agree.
- Share of streams in which PACE uses a tagged score before the block is complete.
- Distribution, median and maximum of the last offset; share of streams in which it equals
  the predicted last offset.
- For each offset 0 to 40: share of streams in which PACE uses the block and the mean
  number of selected trackers that do.
- For each offset 0 to 40, among streams in which PACE does not use the block at that
  issue: median and 90th percentile of the PACE width ratio, and the shares of streams
  with a ratio above and below 1. These ratios do not depend on the injected value.
- For each offset 0 to 40: median and 90th percentile of the ACI width ratio and the share
  above 1; the number of streams in which ACI ever uses the block.

**Experiment 3, shift arm.**
- Distribution of the release at which PACE first uses a tagged score; distribution of K\*
  at tau; share of streams in which they are equal, and in which PACE is earlier or later.
- Distribution of the release at which all five selected trackers use tagged scores.
- Distribution of the ACI first use and of its prediction.
- Misses among the 30 targets from issue tau on (target above the issued radius), for PACE
  and for ACI: distribution, median, and the number of streams in which each method has
  fewer misses.

A quantile of a list is its smallest value with at least the stated fraction of the list
at or below it.

## 8. Reporting rules fixed in advance

1. Every quantity of Sections 5 to 7 is reported as computed, for both laws, whatever it
   shows. No quantity is added, dropped or redefined after the frozen run.
2. If every exact statement holds, the article says so and gives the numbers of checks
   and of boundary cases.
3. If an exact statement fails, the article reports the failure and its count. The cause
   is then examined. A fault in the checking program is reported as a deviation from this
   plan together with the corrected result. A fault in a theorem, in the printed values or
   in the study routine is corrected in the article.
4. If a comparison of Experiment 1 is not consistent, the article reports it and the
   printed value is re-derived.
5. The article describes resistance and response as the same count only in terms of the
   reported distributions: how often and how long PACE and ACI use an injected block, and
   at which release each first uses a shifted score. No test of significance is attached
   to the descriptive quantities.
6. The fixed-profile prediction is described by its reported agreement shares. The article
   does not call it accurate or inaccurate beyond those numbers.
7. Seeds, sizes, laws, the injected value and the thresholds of this plan are not changed
   after the frozen run. The frozen run is made once. A run that stops before writing its
   results is reported and may be repeated unchanged, because it shows no outcome.

## 9. Development, and what was seen before freezing

The program was developed in a separate workspace with numpy 2.5.3 on pilot seeds only:
score entropy 777, PACE seeds from 9,500,000, census seeds from 9,000,000, with at most 60
streams per law and 20,000 census seeds. Pilot outputs are not reported in the article.

The pilot showed the kind of result to expect (for example that K\* = 1 is far more
common after adaptation than at initialization, and that ACI first uses a shifted score
later than PACE). Three design choices were made after the first pilot output and before
this plan was fixed: exact rational evaluation of boundary cases (X3), the partly evicted
block in the predicted last offset, and the record of the adapted state at earlier
issues. No frozen seed was run before this plan was fixed.

Fingerprints:

- Program `controlled_experiments.py`: SHA-256
  `506275778283afc64e456e2d68729d6534086d456fb788379e33f2465b42a3be`
- This plan: its SHA-256 is fixed in `ce_run_once.py`, which refuses to run if the plan or
  the program differs.
