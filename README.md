<h1 align="center">📈 REWIND: Recent-Error Width Inflation and Duration in Online Prediction-Interval Calibration</h1>

<p align="center">
Reproduction repository for the REWIND study by Abdulaziz Alorf and Ahmed Alshwairek (SIGNAL Lab, Qassim University).<br>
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
      <td align="left">Abdulaziz Alorf (Electrical Engineering Department); Ahmed Alshwairek (Mechanical Engineering Department)</td>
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
> **Source basis:** The article is the basis for the scientific statements in this README. The repository holds the code, the archived study outputs that the calculations read and the stored results that regenerated output is compared with. The article itself is not part of the repository.

---

<a name="scope"></a>

### 🎯 Scope

<kbd>🟩 RESEARCH SCOPE</kbd>

A past forecast error can determine the widths of several later prediction intervals. The study calls this effect REWIND (recent-error width inflation and duration) and examines it for online calibrators that use a strict weighted quantile of past scores.

The repository reproduces three kinds of results:

1. the theory checks that accompany the proofs (17 synthetic tests);
2. the post hoc analyses of German and Danish heat-load forecasts, which compare Population-based Adaptive Conformal Ensembles (PACE) with adaptive conformal inference (ACI); and
3. the controlled experiments with complete state records.

#### Limitations

- The heat-load analyses start from archived forecasts of two fixed pretrained models. The repository does not regenerate the forecasts of the full cohorts; Level B repeats one enrolled customer-day and verifies the public German inputs.
- Level A and the controlled experiments run on 64-bit Windows, because exact agreement depends on the supplied interpreter and library files.

---

<a name="main-contributions"></a>

### 💡 Main contributions

<kbd>🟩 STUDY OUTPUTS</kbd>

1. <ins>Selection criterion and breakdown count</ins>: an exact selection criterion for positive age weights; for weights nonincreasing in age, the upper replacement breakdown count, its relation to first selection after a separated shift, and a sharp bound on selection duration.
2. <ins>Tail probability and moments</ins>: for independent, identically distributed scores, the breakdown count determines the leading power of the tail probability of the tracker quantile and, together with the score distribution, which moments are finite.
3. <ins>Irregular feedback</ins>: a bound on time-averaged ACI miscoverage when labels are released at irregular forecast times.
4. <ins>Heat-load analyses</ins>: PACE and ACI interval widths compared on German and Danish heat-load forecasts and grouped by recent exceedances; German traces that identify which past errors contributed to the issued widths.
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
├── reported_values/               # Stored generated values and figure files for comparison
├── controlled_experiments/
│   ├── plan/                      # Frozen plan
│   ├── program/                   # Frozen program
│   ├── results/                   # Stored results and run record
│   └── rerun_experiments.py       # Reruns the experiments and compares
├── environment/                   # Library lock, calculation file list, model records
├── REWIND_software/               # Windows interpreter and 14 library wheels
├── FILE_MANIFEST.csv              # SHA-256 and description of every repository file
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

**Launcher.** Any Python 3.10 or newer starts `run_all.py`. The launcher uses the standard library only.

**Level A and controlled experiments.** Nothing needs to be installed. The launcher builds a private runtime from `REWIND_software/` (CPython 3.12 for 64-bit Windows and the 14 wheels recorded in `environment/requirements.lock`, among them numpy 2.3.5, pandas 2.2.3 and matplotlib 3.10.8) and compares every file with `REWIND_software/files.csv`. That index also lists a typesetting distribution (paths beginning with `r/`) that was used only to typeset the article; no workflow in this repository needs it, and it is not included.

**Level B.** A separate Python environment with a CUDA GPU is required. The recorded package versions are chronos-forecasting 2.2.2, huggingface-hub 0.36.2, numpy 2.1.3, pandas 2.3.3, safetensors 0.8.0, torch 2.7.1+cu126 and transformers 4.57.6; the GPU check compares the installed versions with the recorded ones. The hardware used for the study includes a GeForce GTX 1080 Ti.

> [!IMPORTANT]
> **Use a short folder path.** The launcher refuses file paths of 200 characters or more, and the rerun of the controlled experiments needs shorter paths still. Keep the path of the repository folder to 70 characters or fewer; clone into a short folder, for example:
>
> ```bash
> git clone https://github.com/SIGNALinLab/REWIND-Recent-Error-Width-Inflation-and-Duration-in-Online-Prediction-Interval-Calibration.git REWIND
> ```

> [!NOTE]
> **Files must stay byte for byte.** The repository sets `* -text` in `.gitattributes`, so Git does not convert line endings. Do not edit or re-save repository files before a run; the launcher compares every file with `FILE_MANIFEST.csv`.

---

<a name="public-data-and-pretrained-models"></a>

### 🛰️ Public data and pretrained models

<kbd>🟦 EXTERNAL INPUTS FOR LEVEL B</kbd>

Level A and the controlled experiments need none of the files below. Level B needs them in one input folder outside the repository; the default is a folder named `REWIND_inputs` beside the repository folder, and `--inputs` selects another one. The launcher compares each file with its recorded SHA-256 before use. The files are not redistributed in this repository.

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

The publisher titles of the two datasets are "Three years of hourly data from 3021 smart heat meters installed in Danish residential buildings" (Aalborg) and "PreDist Dataset - Operational data of district heating substations labelled with faults and maintenance information" (German).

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

The TimesFM inference code consists of 12 files under `src/timesfm3/` and the file `LICENSE` of the publisher's repository; their SHA-256 values are recorded in `environment/timesfm_source.json` and `fetch_timesfm_code.py`. The two model configuration files are part of this repository (`environment/chronos_model_configuration.json` and `environment/timesfm_model_configuration.json`); the launcher supplies them.

#### Downloading with the launcher

Run these commands from the repository root. They need an internet connection.

```bash
python fetch_timesfm_code.py
python -I -B run_all.py --level B --stage download-data --german-url <PreDist address>
python -I -B run_all.py --level B --stage download-models
```

Replace `<PreDist address>` with the address of the PreDist file at its publisher:

```text
https://zenodo.org/records/19496480/files/predist_dataset.zip
```

- `fetch_timesfm_code.py` downloads the TimesFM inference code from the publisher's repository at the commit above and writes it to `source_code/forecast_inference/vendor/`.
- `download-data` downloads the Aalborg archive from its Zenodo record and stores it under its name in the input folder. With `--german-url` it also downloads the PreDist archive from the address given; without that option it downloads the Aalborg archive only.
- `download-models` downloads `model.safetensors` of both models from Hugging Face at the revisions above.

Each command verifies the SHA-256 of every file. A file that is already present is verified and not downloaded again.

#### Downloading by hand

Download each file from its publisher record, give it the name shown above and place it in the input folder with this layout:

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

The first command lists the stages. The second compares every repository file with `FILE_MANIFEST.csv` and the list of calculation files with its fingerprint. The third runs the calculations in a temporary folder outside the repository, without network access, and compares all output with the stored copies. It takes a few minutes and ends with `PASS` or `FAIL`. The regenerated files are written to a new folder `regenerated_results/level_a_<time>`, and a report archive is written to `regenerated_results/run_report.zip`.

The stages `analyses`, `tables-figures`, `generated-values` and `proof-tests` run the same complete calculation; `--resume` reuses a matching calculation checkpoint.

#### Level B: public data to one customer-day

After the downloads described above, start the launcher with the interpreter of the Level B environment, or pass the path of that interpreter with `--gpu-python` (shown as `<gpu-python>`):

```bash
python -I -B run_all.py --level B --stage verify-german-inputs --check --gpu-python <gpu-python>
python -I -B run_all.py --level B --smoke --check --gpu-python <gpu-python>
```

The first command checks the clocks and targets of the 44 German cases against the public archive; it runs no forecast. The second prepares one enrolled Aalborg customer-day, runs forecast inference with both models on the GPU, repeats the interval calibration and the scores, and compares the result with the recorded digests.

#### Controlled experiments

```bash
python controlled_experiments/rerun_experiments.py
```

The script checks the frozen plan and program against their fingerprints, builds a private runtime from `REWIND_software/` (the interpreter and the numpy wheel), reruns the experiments and compares the output with `controlled_experiments/results/`. It ends with `RESULT REPRODUCED` or `RESULT NOT REPRODUCED`. Expect 30 to 90 minutes on one CPU core. Output is written to `regenerated_results/controlled_experiments_<time>`.

The plan and the run record are reproduced unchanged. They identify the study files by the fingerprints recorded when the plan was frozen, before this repository was arranged, so the package name and the manifest fingerprint that they cite refer to the authors' working copy. The rerun script checks the same study routines by their individual SHA-256 values.

#### Reproducibility notes

> [!NOTE]
> **Exact comparison.** Regenerated result files and vector figures must match the stored copies byte for byte. Two recorded native rounding differences in the near-threshold proof fixtures are accepted only for the documented pair of exact hashes.

> [!NOTE]
> **Isolation.** Level A does not use the Python installation that starts the launcher for any calculation. It copies the calculation files and the supplied runtime to a temporary folder, checks every file, blocks network access and records every file that each process opens.

> [!NOTE]
> **Additional stored records.** `reference_results/verification/` also holds records of further checks made during the study, and `audit/` holds four standalone check scripts (`check_irregular_clock.py`, `check_width_stratification.py`, `verify_accuracy_conditions.py` and `verify_quantile_and_sources.py`). The launcher does not rerun these four scripts. The reported values are generated from the regenerated results.

---

<a name="training-and-testing"></a>

### 🎛️ Training and testing

<kbd>🟪 MODELS AND EVALUATION</kbd>

<p>
  <kbd>🟪 Training: none</kbd>
  <kbd>🟪 Forecast models: Chronos-2 | TimesFM 3.0</kbd>
  <kbd>🟪 Calibrators: PACE | ACI</kbd>
</p>

No model is trained in this study, so the repository contains no training code. The forecasts come from two fixed pretrained models, Chronos-2 and TimesFM 3.0, used at the revisions listed above without fine-tuning. PACE and ACI are online calibrators: they have no training phase and update their state as measured targets are released.

Testing consists of the comparisons described under Main workflows. The Aalborg comparison of ACI and PACE scores follows a prespecified protocol (`input_data/protocol/aalborg_protocol.md`); the German matched-method score comparison was exploratory.

---

<a name="upstream-material"></a>

### 📚 Upstream material

<kbd>🟧 FOUNDATIONS</kbd>

- [Aalborg heat-meter data](https://zenodo.org/records/6563114)
- [PreDist dataset](https://zenodo.org/records/19496480)
- [Chronos-2](https://huggingface.co/amazon/chronos-2)
- [TimesFM weights](https://huggingface.co/google/timesfm-3.0-pytorch) and [TimesFM code](https://github.com/google-research/timesfm)

Each dataset record names a related journal article; the article cites both.

---

<a name="citation"></a>

### 📝 Citation

<kbd>🟧 HOW TO CITE</kbd>

Until the article is published, please cite it as a submitted manuscript together with this repository:

```bibtex
@misc{alorf2026rewind,
  author       = {Alorf, Abdulaziz and Alshwairek, Ahmed},
  title        = {{REWIND}: Recent-Error Width Inflation and Duration in Online Prediction-Interval Calibration},
  howpublished = {GitHub repository},
  year         = {2026},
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
