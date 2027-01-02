<h1 align="center">📈 REWIND: Recent-Error Width Inflation and Duration in Online Prediction-Interval Calibration</h1>

<p align="center">
Reproduction repository for the REWIND study by Abdulaziz Alorf and Ahmed M. Alshwairekh (SIGNAL Lab, Qassim University).<br>
Strict weighted quantiles | PACE | ACI | Breakdown count | Delayed feedback | German and Danish heat-load forecasts
</p>

<p align="center">
  <a href="https://www.qu.edu.sa/"><img alt="Institution: Qassim University" src="https://img.shields.io/badge/Institution-Qassim%20University-0369A1?style=flat-square&labelColor=0B2E4F"></a>
  <a href="https://www.signalinlab.ai/"><img alt="Research group: SIGNAL Lab" src="https://img.shields.io/badge/Research%20group-SIGNAL%20Lab-0369A1?style=flat-square&labelColor=0B2E4F"></a>
  <a href="https://www.mdpi.com/journal/mathematics"><img alt="Article status: submitted to Mathematics (MDPI)" src="https://img.shields.io/badge/Article-Submitted%20to%20Mathematics%20%28MDPI%29-B45309?style=flat-square&labelColor=0B2E4F"></a>
  <a href="https://polyformproject.org/licenses/strict/1.0.0"><img alt="Project software license: PolyForm Strict 1.0.0" src="https://img.shields.io/badge/Project%20software-PolyForm%20Strict%201.0.0-92400E?style=flat-square&labelColor=0B2E4F"></a>
</p>

<p align="center">
  <kbd>🟦 Level A: CPU, archived forecasts</kbd>
  <kbd>🟪 Level B: GPU, public data</kbd>
  <kbd>🟩 Controlled experiments</kbd>
  <kbd>🟧 Byte-for-byte comparison</kbd>
</p>

---

<a name="quick-navigation"></a>

### 🧭 Quick navigation

<kbd>🟦 README MAP</kbd>

<p align="center">
  <a href="#study-information"><img alt="Study" src="https://img.shields.io/badge/Study-0369A1?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#scope"><img alt="Scope" src="https://img.shields.io/badge/Scope-047857?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#main-contributions"><img alt="Contributions" src="https://img.shields.io/badge/Contributions-047857?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#key-findings"><img alt="Findings" src="https://img.shields.io/badge/Findings-047857?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#repository-structure"><img alt="Repository" src="https://img.shields.io/badge/Repository-4338CA?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#dependencies"><img alt="Dependencies" src="https://img.shields.io/badge/Dependencies-4338CA?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#public-data-and-pretrained-models"><img alt="Data and models" src="https://img.shields.io/badge/Data%20and%20models-0369A1?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#main-workflows"><img alt="Workflows" src="https://img.shields.io/badge/Workflows-4338CA?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#training-and-testing"><img alt="Training and testing" src="https://img.shields.io/badge/Training%20and%20testing-4338CA?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#upstream-material"><img alt="Upstream" src="https://img.shields.io/badge/Upstream-B45309?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#citation"><img alt="Citation" src="https://img.shields.io/badge/Citation-B45309?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#license"><img alt="License navigation" src="https://img.shields.io/badge/License-92400E?style=flat-square&labelColor=0B2E4F"></a>
  <a href="#contact"><img alt="Contact" src="https://img.shields.io/badge/Contact-0369A1?style=flat-square&labelColor=0B2E4F"></a>
</p>

---

<a name="study-information"></a>

### 📌 Study information

<kbd>🟦 STUDY METADATA</kbd>

<div align="center">

<table align="center">
  <thead>
    <tr>
      <th align="left">Item</th>
      <th align="left">Details</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="left">Article</td>
      <td align="left">REWIND: Recent-Error Width Inflation and Duration in Online Prediction-Interval Calibration</td>
    </tr>
    <tr>
      <td align="left">Authors</td>
      <td align="left">Abdulaziz Alorf (Electrical Engineering Department); Ahmed M. Alshwairekh (Mechanical Engineering Department)</td>
    </tr>
    <tr>
      <td align="left">Research group</td>
      <td align="left">SIGNAL Lab</td>
    </tr>
    <tr>
      <td align="left">Institution</td>
      <td align="left">Qassim University</td>
    </tr>
    <tr>
      <td align="left">Article status</td>
      <td align="left">Submitted to <em>Mathematics</em> (MDPI)</td>
    </tr>
  </tbody>
</table>

</div>

> [!NOTE]
> **The REWIND article** is the source of the scientific statements in this README. The article itself is not included. The repository contains the code, the archived study outputs that serve as inputs and the reference results for comparison.

---

<a name="scope"></a>

### 🎯 Scope

<kbd>🟩 RESEARCH SCOPE</kbd>

A past forecast error can determine the widths of several later prediction intervals. The study calls this effect REWIND (recent-error width inflation and duration) and examines it for online calibrators that use a strict weighted quantile of past scores.

The repository reproduces three kinds of results:

1. The theory checks that accompany the proofs (17 synthetic tests).
2. Post hoc analyses of German and Danish heat-load forecasts comparing Population-based Adaptive Conformal Ensembles (PACE) with adaptive conformal inference (ACI).
3. Controlled experiments with complete state records.

#### Limitations

- The heat-load analyses use archived forecasts from two fixed pretrained models. The repository does not regenerate forecasts for the full cohorts. Level B repeats the forecasts for one enrolled customer-day and verifies the public German inputs.
- Level A and the controlled experiments run on 64-bit Windows because exact agreement depends on the supplied interpreter and library files.

---

<a name="main-contributions"></a>

### 💡 Main contributions

<kbd>🟩 STUDY OUTPUTS</kbd>

1. <ins>Selection criterion and breakdown count</ins>: an exact selection criterion for positive age weights. For weights nonincreasing in age, the study gives the upper replacement breakdown count, relates it to first selection after a separated shift and proves a sharp bound on selection duration.
2. <ins>Tail probability and moments</ins>: for independent, identically distributed scores, the breakdown count determines the leading power in the tail probability of the tracker quantile. Together with the score distribution, it determines which moments are finite.
3. <ins>Irregular feedback</ins>: a bound on time-averaged ACI miscoverage when labels are released at irregular forecast times.
4. <ins>Heat-load analyses</ins>: comparisons of PACE and ACI interval widths for German and Danish heat-load forecasts, grouped by recent exceedances. The German traces identify which past errors contributed to the issued widths.
5. <ins>Controlled experiments</ins>: simulated score streams with complete state records that test the exact statements directly.

---

<a name="key-findings"></a>

### 🔎 Key findings

<kbd>🟩 RESULTS SUMMARY</kbd>

- For trackers that use a strict weighted quantile, a group of scores above all others supplies the quantile exactly when its weight share reaches the upper-tail probability. Below this threshold, recent high scores raise the effective quantile level among older scores.
- For weights nonincreasing in age, the upper replacement breakdown count equals the number of releases to first selection after a separated upward shift.
- In post hoc analyses of German and Danish heat-load forecasts, the median PACE/ACI width ratio was higher after two adjacent exceedances than after a lone exceedance.
- In the frozen run of the controlled experiments (2,000 simulated streams for each of two score distributions), every exact statement held.

---

<a name="repository-structure"></a>

### 🗂️ Repository structure

<kbd>🟪 IMPLEMENTATION MAP</kbd>

```text
.
├── run_all.py                     # Launcher for Level A and Level B
├── run_all.bat                    # Forwards its arguments to run_all.py
├── fetch_timesfm_code.py          # Downloads the TimesFM inference code for Level B
├── source_code/
│   ├── data_preparation/          # Public-data readers and input verification
│   ├── forecast_inference/        # Forecasts with the pretrained models (Level B)
│   ├── interval_calibration/      # PACE tracker, ACI and matched calibrators
│   ├── evaluation/                # Width, exceedance and score analyses
│   ├── reporting/                 # Calculation workflow and value generation
│   └── theory_checks/             # Checks that accompany the proofs
├── audit/                         # Check scripts and control records
├── tests/                         # Distributional and synthetic tests with their fixtures
├── input_data/                    # Protocols, settings and dataset release records
├── archived_outputs/              # Archived study outputs read by the calculations
├── reference_results/             # Stored results that regenerated files must match
├── reported_values/               # Reference values and figures for comparison
├── controlled_experiments/
│   ├── plan/                      # Frozen plan
│   ├── program/                   # Frozen program
│   ├── results/                   # Stored results and run record
│   └── rerun_experiments.py       # Reruns the experiments and compares results
├── environment/                   # Library lock, calculation file list, model records
├── REWIND_software/               # Windows interpreter and 14 library wheels
├── FILE_MANIFEST.csv              # SHA-256 checksums and file descriptions
├── CITATION.cff
├── LICENSE
└── README.md
```

`FILE_MANIFEST.csv` covers every file except those in `REWIND_software/`, which has its own index (`REWIND_software/files.csv`). The launcher creates `regenerated_results/` for new output, and `fetch_timesfm_code.py` creates `source_code/forecast_inference/vendor/`; neither folder is tracked.

Some messages in the code use the study's internal labels: E21 for the pinned GPU Python environment, E33 for the German campaign and E34 for the Aalborg campaign.

---

<a name="dependencies"></a>

### 🧱 Dependencies

<kbd>🟪 SOFTWARE STACK</kbd>

<p>
  <kbd>🟪 Launcher: Python &gt;= 3.10</kbd>
  <kbd>🟪 Level A: supplied CPython 3.12 + 14 wheels</kbd>
  <kbd>🟪 Level B: PyTorch 2.7.1 + CUDA</kbd>
</p>

**Launcher.** `run_all.py` requires Python 3.10 or newer and uses only the standard library.

**Level A and controlled experiments.** No installation is required. The launcher builds a private runtime from `REWIND_software/` and checks each file against `REWIND_software/files.csv`. The folder contains CPython 3.12 for 64-bit Windows and the 14 wheels listed in `environment/requirements.lock`, including numpy 2.3.5, pandas 2.2.3 and matplotlib 3.10.8. The index entries beginning with `r/` refer to software used only to typeset the article. The workflows do not need this software, so it is omitted.

**Level B.** A separate Python environment with a CUDA GPU is required. The recorded versions are chronos-forecasting 2.2.2, huggingface-hub 0.36.2, numpy 2.1.3, pandas 2.3.3, safetensors 0.8.0, torch 2.7.1+cu126 and transformers 4.57.6. The GPU check verifies that the installed versions match. The study hardware included a GeForce GTX 1080 Ti.

> [!IMPORTANT]
> **Use a short folder path.** Keep the full path to the repository folder at 70 characters or fewer. The launcher rejects file paths of 200 characters or more, and the controlled experiments need shorter paths. The command below clones the repository into a folder named `REWIND`.
>
> ```bash
> git clone https://github.com/SIGNALinLab/REWIND-Recent-Error-Width-Inflation-and-Duration-in-Online-Prediction-Interval-Calibration.git REWIND
> ```

> [!NOTE]
> **Keep the files unchanged.** The `* -text` setting in `.gitattributes` prevents Git from converting line endings. The launcher checks file contents against `FILE_MANIFEST.csv`, so do not edit or re-save files before a run.

---

<a name="public-data-and-pretrained-models"></a>

### 🛰️ Public data and pretrained models

<kbd>🟦 EXTERNAL INPUTS FOR LEVEL B</kbd>

Only Level B requires the inputs listed below. Store the datasets and model weights in one folder outside the repository. By default, the launcher looks for `REWIND_inputs` beside the repository folder. Use `--inputs` to specify another location. The launcher verifies each file's SHA-256 before use. These files are not redistributed here.

<div align="center">

<table align="center">
  <thead>
    <tr>
      <th align="left">Input</th>
      <th align="left">Publisher record</th>
      <th align="left">Version</th>
      <th align="left">License</th>
      <th align="right">Size</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="left">Aalborg heat-meter data</td>
      <td align="left"><a href="https://zenodo.org/records/6563114">Zenodo record 6563114</a>, doi:10.5281/zenodo.6563114</td>
      <td align="left">1.1.0</td>
      <td align="left">CC BY 4.0</td>
      <td align="right">3,271,447,137 bytes</td>
    </tr>
    <tr>
      <td align="left">German PreDist data</td>
      <td align="left"><a href="https://zenodo.org/records/19496480">Zenodo record 19496480</a>, doi:10.5281/zenodo.19496480</td>
      <td align="left">v2</td>
      <td align="left">CC BY 4.0</td>
      <td align="right">266,814,500 bytes</td>
    </tr>
    <tr>
      <td align="left">Chronos-2 weights</td>
      <td align="left"><a href="https://huggingface.co/amazon/chronos-2">Hugging Face, amazon/chronos-2</a></td>
      <td align="left">Revision listed below</td>
      <td align="left">Apache License 2.0</td>
      <td align="right">477,930,472 bytes</td>
    </tr>
    <tr>
      <td align="left">TimesFM 3.0 weights</td>
      <td align="left"><a href="https://huggingface.co/google/timesfm-3.0-pytorch">Hugging Face, google/timesfm-3.0-pytorch</a></td>
      <td align="left">Revision listed below</td>
      <td align="left">TimesFM Non-Commercial License v1.0</td>
      <td align="right">1,322,898,824 bytes</td>
    </tr>
    <tr>
      <td align="left">TimesFM inference code</td>
      <td align="left"><a href="https://github.com/google-research/timesfm">GitHub, google-research/timesfm</a></td>
      <td align="left">Commit listed below</td>
      <td align="left">Apache License 2.0</td>
      <td align="right">13 files</td>
    </tr>
  </tbody>
</table>

</div>

The publishers list the two datasets as "Three years of hourly data from 3021 smart heat meters installed in Danish residential buildings" (Aalborg) and "PreDist Dataset - Operational data of district heating substations labelled with faults and maintenance information" (German).

Model revisions and code commit:

```text
amazon/chronos-2              revision  29ec3766d36d6f73f0696f85560a422f50e8498c
google/timesfm-3.0-pytorch    revision  43046b85ec22d584a13f8098c2ed39c889e129c2
google-research/timesfm       commit    918df02c9d366b2145bc5876135fa2131d3ed2a6
```

File names at the publisher and in the input folder:

```text
File at the publisher                                     Name in the input folder
3_years_3021_smart_heat_meters_residential_denmark.zip    aalborg-heat-meters-v1.1.zip
predist_dataset.zip                                       predist-v2.zip
model.safetensors  (amazon/chronos-2)                     chronos2/model.safetensors
model.safetensors  (google/timesfm-3.0-pytorch)           timesfm3/model.safetensors
```

SHA-256 values of the files in the input folder:

```text
2db920df7cd35f8f529cbaf917e97b41fec9f3562de800e4f021ca26afe8a958  aalborg-heat-meters-v1.1.zip
bbd95677835110a953146441f2215ad4ebd207bf3aca70496ce799605cfc218e  predist-v2.zip
ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42  chronos2/model.safetensors
a7592b0a8432baee54483254e5647856911ce69e09d09a9bb65904b2d98f17da  timesfm3/model.safetensors
```

The TimesFM inference code comes from 12 files under `src/timesfm3/` in the publisher's repository. The download also includes the publisher's `LICENSE` file. The SHA-256 values are recorded in `environment/timesfm_source.json` and `fetch_timesfm_code.py`. The launcher supplies both model configurations from this repository (`environment/chronos_model_configuration.json` and `environment/timesfm_model_configuration.json`).

#### Downloading with the launcher

Run these commands from the repository root. They need an internet connection.

```bash
python fetch_timesfm_code.py
python -I -B run_all.py --level B --stage download-data --german-url <PreDist address>
python -I -B run_all.py --level B --stage download-models
```

Replace `<PreDist address>` with the following PreDist download URL from Zenodo.

```text
https://zenodo.org/records/19496480/files/predist_dataset.zip
```

- `fetch_timesfm_code.py` downloads the TimesFM inference code from the publisher's repository at the commit above and writes it to `source_code/forecast_inference/vendor/`.
- `download-data` saves the Aalborg archive from Zenodo under the input file name shown above. It downloads the PreDist archive only if you supply its address with `--german-url`.
- `download-models` downloads `model.safetensors` for each model from Hugging Face at the revisions listed above.

Each command checks the SHA-256 of every file, including files already present. Only missing files are downloaded.

#### Downloading by hand

Run `python fetch_timesfm_code.py` from the repository root to fetch the TimesFM code and license. Download the datasets and model weights from their publisher records and save them in the input folder as shown below.

```text
REWIND_inputs/
├── aalborg-heat-meters-v1.1.zip
├── predist-v2.zip
├── chronos2/
│   └── model.safetensors
└── timesfm3/
    └── model.safetensors
```

For the model weights, open the "Files and versions" page of the model, select the revision listed above and download `model.safetensors`. Consult each publisher record for the terms that apply to reuse.

---

<a name="main-workflows"></a>

### ▶️ Main workflows

<kbd>🟪 REPRODUCTION PATHS</kbd>

<p>
  <kbd>🟪 Workflow: Level A</kbd>
  <kbd>🟪 Workflow: Level B</kbd>
  <kbd>🟪 Workflow: Controlled experiments</kbd>
</p>

<div align="center">

<table align="center">
  <thead>
    <tr>
      <th align="left">Workflow</th>
      <th align="left">Needs</th>
      <th align="left">What is rerun</th>
      <th align="left">Comparison</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="left">Level A</td>
      <td align="left">64-bit Windows; no GPU; no download</td>
      <td align="left">12 calculations on 464 archived input files; the theory checks with their 17 synthetic tests</td>
      <td align="left">47 result files (6 of them vector figure files), 5 files of generated values and their origins, and 8 theory-check output files against the stored copies</td>
    </tr>
    <tr>
      <td align="left">Level B</td>
      <td align="left">CUDA GPU; public data and weights</td>
      <td align="left">Clocks and targets of the 44 German cases; forecasts, interval calibration and scores for one enrolled Aalborg customer on 1 January 2020</td>
      <td align="left">Recorded values in <code>input_data/</code> and recorded digests in <code>audit/smoke_controls.json</code></td>
    </tr>
    <tr>
      <td align="left">Controlled experiments</td>
      <td align="left">64-bit Windows; one CPU core</td>
      <td align="left">All simulated streams of the frozen plan</td>
      <td align="left">Three result tables byte for byte; the summary apart from the recorded running time</td>
    </tr>
  </tbody>
</table>

</div>

Run every command from the repository root in a Windows terminal. In the commands, `python` stands for a Python 3.10 or newer interpreter.

#### Level A: archived forecasts to every reported value

```bash
python -I -B run_all.py --list
python -I -B run_all.py --stage verify-inputs --check
python -I -B run_all.py --level A --check
```

`--list` shows the available stages. The `verify-inputs` stage checks the repository files against `FILE_MANIFEST.csv` and verifies the fingerprint of the calculation file list. Level A runs the calculations offline in a temporary folder outside the repository and compares all output with the stored copies. The run takes a few minutes and ends with `PASS` or `FAIL`. The launcher writes the regenerated files to a new folder, `regenerated_results/level_a_<time>`, and the report to `regenerated_results/run_report.zip`.

The stages `analyses`, `tables-figures`, `generated-values` and `proof-tests` run the same complete calculation; `--resume` reuses a matching calculation checkpoint.

#### Level B: public data to one customer-day

After downloading the inputs, run the launcher with the Level B Python interpreter or specify its path with `--gpu-python` (shown below as `<gpu-python>`).

```bash
python -I -B run_all.py --level B --stage verify-german-inputs --check --gpu-python <gpu-python>
python -I -B run_all.py --level B --smoke --check --gpu-python <gpu-python>
```

The `verify-german-inputs` stage checks the clocks and targets of the 44 German cases against the public archive without running forecasts. With `--smoke`, the launcher prepares data for one enrolled Aalborg customer-day and runs both forecast models on the GPU. It then recalibrates the intervals, recomputes the scores and compares the results with the recorded digests.

#### Controlled experiments

```bash
python controlled_experiments/rerun_experiments.py
```

The script checks the frozen plan and program against their fingerprints, builds a private runtime from `REWIND_software/` (the interpreter and the numpy wheel), reruns the experiments and compares the output with `controlled_experiments/results/`. A completed comparison prints `RESULT REPRODUCED` or `RESULT NOT REPRODUCED`. If an error prevents the comparison from finishing, the script prints `RESULT NOT DONE`. Expect 30 to 90 minutes on one CPU core. Output is written to `regenerated_results/controlled_experiments_<time>`.

The plan and run record are unchanged. They identify the study files by the fingerprints recorded when the plan was frozen, before the repository was organized. The package name and manifest fingerprint therefore refer to the authors' working copy. The rerun script checks the same study routines against their individual SHA-256 values. For each score distribution, the intervention schedule in Section 3 of the plan assigns 133 or 134 streams to each of the 15 phases of the replacement cycle.

#### Reproducibility notes

> [!NOTE]
> **Exact comparison.** Level A compares regenerated results and vector figures with the stored copies byte for byte. For `.gz` files, it compares the decompressed contents. Two recorded native rounding differences in the near-threshold proof fixtures are accepted only for the documented pair of exact hashes.

> [!NOTE]
> **Isolation.** Level A uses the supplied interpreter for all calculations. The local Python installation runs only the launcher. Level A copies the calculation files and runtime to a temporary folder, checks every file, blocks network access and records which files each process opens.

> [!NOTE]
> **Additional checks.** `reference_results/verification/` contains records of other checks made during the study. The launcher does not run the four standalone scripts in `audit/` (`check_irregular_clock.py`, `check_width_stratification.py`, `verify_accuracy_conditions.py` and `verify_quantile_and_sources.py`). It computes the reported values from the results of the current run.

---

<a name="training-and-testing"></a>

### 🎛️ Training and testing

<kbd>🟪 MODELS AND EVALUATION</kbd>

<p>
  <kbd>🟪 Training: none</kbd>
  <kbd>🟪 Forecast models: Chronos-2 | TimesFM 3.0</kbd>
  <kbd>🟪 Calibrators: PACE | ACI</kbd>
</p>

The study uses the two pretrained models, Chronos-2 and TimesFM 3.0, at the fixed revisions listed above. Neither model is trained or fine-tuned in this study, and the repository contains no training code. The online calibrators PACE and ACI require no training phase. They update their state as measured targets are released.

Testing consists of the comparisons described under Main workflows. The Aalborg comparison of ACI and PACE scores follows a prespecified protocol (`input_data/protocol/aalborg_protocol.md`). The German matched-method score comparison was exploratory.

---

<a name="upstream-material"></a>

### 📚 Upstream material

<kbd>🟧 FOUNDATIONS</kbd>

- [Aalborg heat-meter data](https://zenodo.org/records/6563114)
- [PreDist dataset](https://zenodo.org/records/19496480)
- [Chronos-2](https://huggingface.co/amazon/chronos-2)
- [TimesFM weights](https://huggingface.co/google/timesfm-3.0-pytorch) and [TimesFM code](https://github.com/google-research/timesfm)

The REWIND article cites the journal papers listed in the two dataset records.

---

<a name="citation"></a>

### 📝 Citation

<kbd>🟧 HOW TO CITE</kbd>

Until the article is published, please cite it as a submitted manuscript together with this repository:

```bibtex
@misc{alorf2026rewind,
  author       = {Alorf, Abdulaziz and Alshwairekh, Ahmed},
  title        = {{REWIND}: Recent-Error Width Inflation and Duration in Online Prediction-Interval Calibration},
  howpublished = {GitHub repository},
  year         = {2027},
  url          = {https://github.com/SIGNALinLab/REWIND-Recent-Error-Width-Inflation-and-Duration-in-Online-Prediction-Interval-Calibration},
  note         = {Article submitted to Mathematics (MDPI)}
}
```

---

<a name="license"></a>

### 🔒 License

<kbd>🟧 PRE-PUBLICATION TERMS</kbd>

<p>
  <a href="https://polyformproject.org/licenses/strict/1.0.0"><img alt="Current project-specific software license: PolyForm Strict 1.0.0" src="https://img.shields.io/badge/Project%20software%20now-PolyForm%20Strict%201.0.0-92400E?style=flat-square&labelColor=0B2E4F"></a>
  <a href="https://polyformproject.org/licenses/noncommercial/1.0.0"><img alt="Future project-specific software license: PolyForm Noncommercial 1.0.0" src="https://img.shields.io/badge/Project%20software%20after%20publication-PolyForm%20Noncommercial%201.0.0-047857?style=flat-square&labelColor=0B2E4F"></a>
</p>

> [!IMPORTANT]
> **Pre-publication license:** To the extent that the authors have authority to license the relevant copyright interests, the project-specific software is currently made available under the [PolyForm Strict License 1.0.0](https://polyformproject.org/licenses/strict/1.0.0).
>
> **After publication:** After publication of the article, the project-specific software will be made available under the [PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0).
>
> **Third-party material:** Third-party material remains subject to its own copyright, license terms and notices: the CPython interpreter and the library wheels in `REWIND_software/` (the PyMuPDF wheel is dual-licensed under the GNU Affero General Public License version 3 or a commercial license from Artifex), the notices in `source_code/theory_checks/`, the TimesFM terms in `environment/timesfm_license.txt`, and the public datasets and model weights, which are not redistributed here.
>
> **Non-software material:** These statements do not assign PolyForm terms to stored results, archived study outputs or other non-software material.

See `LICENSE` for the full notice.

---

<a name="contact"></a>

### 📧 Contact

<kbd>🟦 STUDY CONTACT</kbd>

For questions or suggestions about this repository, please contact SIGNAL Lab:

- Email: [contact@signalinlab.ai](mailto:contact@signalinlab.ai)
- Research group: [SIGNAL Lab](https://www.signalinlab.ai/)
