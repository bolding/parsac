# Plan: parsac with GOTM pre-v8

*Branch `feature/gotm-v8` of bolding/parsac (forked from BoldingBruggeman/parsac),
2026-12-28. Plan only: no code changed yet.*

parsac drives GOTM through files: per run it copies the setup into a work folder, writes
the parameter values into `gotm.yaml`, starts the Fortran executable (`gotm`, in a
subprocess) and reads the NetCDF output. Its runs are spread over workers by
`mpi4py.futures` (MPI) or a `ProcessPoolExecutor`. The README and CI target GOTM v6.0
(gotm-model/code). GOTM pre-v8 (gotm-model/gotm-v8, branch `pre-v8`) is where GOTM's
development is now. It has the same `gotm` executable, plus a Python package (`gotm`)
that runs simulations in-process: `gotm.Simulation`, `gotm.Columns` (many columns in
one process), `gotm.Ensemble`.

## What was tried (pre-v8 `3d6844bb`)

In a venv on top of the `gotm` conda environment (scipy, SALib, tqdm added; parsac
installed editable), with a copy of `examples/` (`/archive/kb/tmp/parsac-v8`):

- parsac's unit tests pass.
- `examples/nns_annual/gotm.yaml` (configuration version 6) is refused by the pre-v8
  executable: "version 6 … does not match version 7".
- `gotm-py update gotm.yaml` (GOTM's package) updates it to version 7. Only
  `eq_state/*` → `equation_of_state/*` and `mimic_3d/int_press/*` →
  `mimic_3d/int_pressure/gradients/*` move; no value changes. The setting paths the
  examples vary (`turbulence/turb_param/k_min`, `surface/u10/scale_factor`,
  `surface/v10/scale_factor`) are the same.
- With the updated file (run shortened to January 2022), all three examples run
  unchanged on the pre-v8 executable: `ensemble_gotm.py` (27 members),
  `sensitivity_gotm.py` (Sobol) and `optimize_gotm.py` (differential evolution, with
  `reltol` 0.01). The output layout parsac reads is the same: `temp`, `salt`, `h` on
  (time, z, lat, lon), `time` in seconds.
- One model run of the example takes 0.4 s. 28 runs on 20 workers take 10 s: copying the
  setup, writing YAML, starting the executable and reading NetCDF cost more than the
  model here.

So parsac works with pre-v8 as it is. What is needed is updated examples, docs and CI.
What is worth doing is using GOTM's Python package.

## Steps

### 1. parsac on pre-v8, the executable road (small)

1. `examples/nns_annual/gotm.yaml` updated to version 7 (`gotm-py update`; keep the
   comments GOTM writes with `--gotm gotm`).
2. A clear error for an old configuration: parsac reads `gotm.yaml` already (start,
   stop, restart). If its `version` is older than the executable's, say so and name
   `gotm-py update` (before any run starts, not as a failed run per worker).
3. README: GOTM pre-v8 instead of v6.0. Installation: the Python package with its
   executable (`git clone --recursive -b pre-v8 https://github.com/gotm-model/gotm-v8`,
   `pip install .`; it needs `setupkit` from GitHub, and the build fetches the add-on
   `vertical-grids`), or CMake for the executable alone. Updating setups:
   `gotm-py update`.
4. CI (`.github/workflows/test.yml`): build GOTM pre-v8 instead of v6.0. Pin a commit:
   pre-v8 is rebuilt from time to time, which would otherwise break CI. The examples run
   as now. GOTM's package needs Python ≥ 3.10 (its `requires-python`), so the matrix
   and parsac's `requires-python` start at 3.10 (now 3.9).

### 2. An in-process GOTM runner (the main gain)

A runner on GOTM's Python package beside the executable one, with the same interface
(`get_parameter`, `request_comparison`, `record_output`), so that a run script changes
in one argument (e.g. `parsac.job.gotm.Simulation(setup, backend="python")`):

- **No copying, no YAML writing:** the configuration is loaded once per worker
  (`gotm.Config`), and the parameter values are set in memory (`cfg[path] = value`). The
  setup folder is the working directory, read only; each run writes to its own output id
  (`output_id`).
- **No executable start:** `gotm.Simulation(cfg, output_id=…, python_io=True)` in the
  worker process.
- **Results without NetCDF (second stage):** a component that records the requested
  expressions at the observation times while the model runs, and `collect` that returns
  them. First stage: keep the NetCDF output and parsac's `OutputExtractor` unchanged.
- **Restart chains** (`args_per_run`): consecutive `Simulation`s in the worker, the
  restart of each named by the run (see 4).
- **A run after a run in the same process.** parsac's workers live for the whole
  experiment. GOTM's package allows one simulation at a time per process. Whether a
  run after other runs is bit for bit the fresh run must be tested (GOTM keeps state in
  Fortran module variables; turbulence is free of them since `3d6844bb`, the mean flow
  is being changed now). Until that holds, the runner starts a fresh worker per run (as
  `gotm.Ensemble` does: `max_tasks_per_child=1`), which keeps most of the gain (no setup
  copy, no YAML, no NetCDF read).
- **Benchmark:** the nns example, executable against in-process, per run and per
  experiment.

### 3. Many parameter sets in one process (when GOTM allows it)

`gotm.Columns` steps many columns together in one process (bit-identical to single
runs). Columns may differ in their location, initial profiles and **input settings**
(file, `constant_value`, `scale_factor`, `offset`), not in model parameters. So:

- parameter sets that differ only in input settings (the examples' wind
  `scale_factor`s) can already run as columns of one `gotm.Columns`, one evaluation per
  column;
- parameter sets that differ in model parameters (`k_min`) cannot, until GOTM makes such
  parameters per column. After the mean-flow work this is a question for GOTM.

A runner option groups the pending evaluations of a generation (optimisation) or a
sample (sensitivity) into batches of columns. This needs parsac's pool to hand a worker
several evaluations at once.

### 4. Large ensembles and restart files

Together with gotm-ensemble's plan (`docs/plan_dispatch.md` in bolding/gotm-ensemble):

- parsac's dispatch (`mpi4py.futures`) stays for runs of one process each;
- evaluations that need several MPI processes (a gotm-ensemble box run, a coupled run)
  need groups of processes per evaluation (couplerkit's task farm, planned there);
- every run gets an id that names its output and restart files (ensemble, member,
  cycle), for restart chains across jobs and for ensemble forecasting. GOTM writes
  `restart<output_id>.nc` already; reading a named restart file needs a setting in
  GOTM (requested).

### 5. Upstream

The changes of steps 1-2 would also suit BoldingBruggeman/parsac. Whether and when to
open a pull request there is KB's decision (with Jorn Bruggeman, parsac's author).

## Decisions (KB, 2026-12-28)

- **GOTM pre-v8 only.** v6 users are pointed at `gotm-py update` for their setups.
- **CI installs GOTM's Python package with pip** (from the pre-v8 clone, at a pinned
  commit). It gives the executable as well, so the examples on the executable road run
  as now. The in-process runner of step 2 needs the package anyway, so one install
  tests both roads. pip fetches setupkit (pinned in GOTM's dependencies) and CMake
  fetches vertical-grids from GitHub by themselves. A CMake build would give only the
  executable.
- **The in-process runner is an option of the existing GOTM job:**
  `parsac.job.gotm.Simulation(setup, backend="python")` (default `"executable"`). Run
  scripts change in one argument, and the code for parameters, observations and
  output stays shared.
