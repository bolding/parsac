# Plan: parsac with GOTM pre-v8

*Branch `feature/gotm-v8` of bolding/parsac (forked from BoldingBruggeman/parsac),
2026-12-28; revised for GOTM pre-v8 `67c366aa` the same day, and again for GOTM's
TODO 155 (exact restarts) and TODO 156 (configuration per column), merged into pre-v8
(`2f176320`). Steps 1 and 2 (cheap start) are done; see the status below.*

parsac drives GOTM through files: per run it copies the setup into a work folder, writes
the parameter values into `gotm.yaml`, starts the Fortran executable (`gotm`, in a
subprocess) and reads the NetCDF output. Its runs are spread over workers by
`mpi4py.futures` (MPI) or a `ProcessPoolExecutor`. The README and CI target GOTM v6.0
(gotm-model/code). GOTM pre-v8 (gotm-model/gotm-v8, branch `pre-v8`) is where GOTM's
development is now. It has the same `gotm` executable, plus a Python package (`gotm`)
that runs simulations in-process: `gotm.Simulation`, `gotm.Columns` (many columns in
one process), `gotm.Ensemble`.

## Status (2026-12-29): paused until GOTM v8 is released

KB's decision: the main parsac work is done; the fine-tuning waits for the v8 release.

**Done (tested with GOTM pre-v8 `10babc6a`):**
- Step 1: parsac runs on pre-v8 through the `gotm` executable. A configuration older
  than version 7 is refused with a hint to `gotm-py update`. CI installs GOTM from the
  private repo with pip (deploy key, secret `GOTM_V8_KEY`), one Python (3.12), and runs
  the examples with a short optimisation (`--maxgen 2`). The full optimisation runs
  locally on orca (127 s, 231 runs).
- Step 2, the part that gave the speed: a one-day check of the configuration replaces
  the full serial run at the start (a failing check falls back to the full run, so a
  wrong configuration still stops parsac with GOTM's error), and mpi4py is imported only
  for MPI runs. Full year, 20 workers: 20 sets 9.0 s (was 17.4), 100 sets 36.2 s
  (was 46.0); in-process GOTM would be 6.9 s and 34.1 s.
- Measured: the executable costs the same per run as in-process GOTM; batching in
  `gotm.Columns` gains nothing for 1-D columns; Python I/O is now 5.6 s against 4.7 s
  for Fortran I/O per year.

**Missing (after v8):**
- Step 2, the rest: the in-process runner (`gotm.Simulation` in the workers, Fortran
  I/O). Small gain (about 2 s per worker start plus the copy of the setup). KB: decide
  after `fortran_io` (GOTM's TODO 159, `gotm_columns members.nc`) is settled.
- Step 3: batches through `gotm.Columns` with Fortran I/O; useful mainly where many
  short runs dominate.
- Step 4: a member id per run in parsac's database, the configuration saved per member
  (members.nc), restart file names per id (ensemble forecasting).
- Step 5: offer the changes upstream (BoldingBruggeman/parsac).
- GitHub Actions must be enabled on bolding/parsac (web UI) before CI runs.
- In GOTM: CVMix, seagrass, massflux, sediment heat and seiches are in `gotm.Columns`
  since `a39822cf` (parameters per column, methods shared). Since `62c4cdfe`: whole columns on threads (`gotm.Columns(threads=N)`,
  OpenMP builds), `temperature/type` and `salinity/type` per column (they were shared by
  mistake; parsac never batched, so it was not affected), the air-sea types shared. Full year,
  20 members, Fortran I/O, orca: 1 thread 101 s, 10 threads 30.7 s, 20 threads 36.3 s,
  against 9.0 s for parsac's 20 processes: processes stay faster for independent runs.
  Repeated on `593998b4`: syncing the output only on close changes nothing; with output
  off, 10 threads 13.8 s and 20 threads 13.1 s against 7.5 s for 20 processes.
  On `4ef38ee9` (output prepared in the threads): with output, 10 threads 19.4 s (was
  31.0); without, 12.7 s. Processes stay faster.
  Waiting for KB: TODO 159; FABM in `gotm.Columns`;.

## What was tried (pre-v8 `3d6844bb`, repeated on `67c366aa`)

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

- On `67c366aa` (`/archive/kb/tmp/parsac-v8/reuse`): in one process, runs with
  `k_min` 1e-6, 1e-8, 1e-6 one after the other give bit for bit the results of each run
  in a fresh process. `gotm.Columns` still refuses columns that differ in `k_min`
  (a model parameter, shared by the columns of a process). Two columns that differ in
  `surface/u10/scale_factor` (an input setting) run together, each writing its own
  restart file (`restart_out`).

- On `2f176320` (`/archive/kb/tmp/parsac-v8/v156`, nns example, one month): three
  parameter sets (`k_min` 1e-6/1e-8/1e-5 with different wind `scale_factor`s) in one
  `gotm.Columns(base, overrides=..., members_file="members.nc")` give bit for bit the
  results of single `gotm.Simulation`s of `gotm.config_for(base, overrides)`. One member
  rerun with `gotm.Columns.from_members("members.nc", ids=[...])` in a fresh folder is the
  same. A different `turbulence/turb_method` is refused with `gotm.SharedSettingError`
  (`.paths == ['turbulence/turb_method']`). A restart chain per column (15 + 16 days) is
  bit for bit the 31-day run (temperature and salinity). A restart of the wrong time
  stops the run (a Fortran error, which ends the process).

So parsac works with pre-v8 as it is. What is needed is updated examples, docs and CI.
What is worth doing is using GOTM's Python package.

## Steps

### 1. parsac on pre-v8, the executable road (small)

*Done 2026-12-28 (commit on `feature/gotm-v8`): the example updated with
`gotm-py update --gotm gotm` (note: `eq_state/method: jackett` became
`equation_of_state/method: full_teos-10`, GOTM's mapping), `check_config_version`,
README, CI (one Python, 3.12; GOTM `10babc6a` installed with pip; the private
gotm-model/gotm-v8 needs the secret `GOTM_V8_KEY`, without it the examples are skipped;
`optimize_gotm.py --maxgen 2`), Python >= 3.10. The three examples run on orca with the
full-year setup.*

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

**Speed, measured (orca, 20 cores, GOTM `2f176320`; `/archive/kb/tmp/parsac-v8/bench`):**
the nns example over one year, 100 parameter sets (`k_min`, wind scale factors) on 20
workers, and 5 on 1 worker. The results are the same, bit for bit, on all roads.

| road | 100 sets, 20 workers | per run, 1 worker |
|---|---|---|
| parsac today (copy setup, write YAML, `gotm` executable, read NetCDF) | 53 s | 6.0 s |
| in-process `gotm.Simulation`, GOTM's Fortran I/O | 34 s | 4.6 s |
| in-process `gotm.Simulation`, Python I/O (`python_io=True`) | 97 s | 11.5 s |
| batched `gotm.Columns` (needs Python I/O) | 101 s | 11.5 s |

- **Corrected (repeated on an idle orca):** the difference is a fixed cost, not a cost
  per run. Full year, 20 workers: 20 sets (one round) 17.4 s against 7.0 s, 100 sets
  46.0 s against 35.8 s, so every further round costs both roads the same (about 7.2 s).
  One month, 1 worker: parsac 3.5 s for 1 set and 7.7 s for 10, in-process 0.5 s and
  4.4 s: per run 0.46 s against 0.43 s. The `gotm` executable alone takes as long as the
  in-process run (4.7 s against 4.6 s for a year); copying the setup, writing the YAML
  and reading the output take about 0.1 s per run.
- The fixed cost is parsac's start (`Experiment.start`): the worker pool starts, and one
  evaluation at the median parameters runs **alone**, before all others (a whole model
  run with the other workers idle), to check the setup and learn the outputs. The bench's
  in-process road skipped that run; an in-process runner inside parsac would pay it too.
- So for speed the executable road is as good as in-process, apart from parsac's start.
- **Done (2026-12-28):** parsac's start made cheap, on every road.
  - The check is a short run (`Runner.check`; for GOTM one day of model time in a
    temporary copy of the setup, in the main process). It shows that the configuration,
    the input files and the output expressions work, and gives the outputs for the
    database. If it fails, the full evaluation runs alone as before and gives the real
    error (checked: missing input file, wrong expression; both stop before any other
    run). The full evaluation with the median parameters, recorded by the optimisation
    (generation −1), runs together with the first generation; its failure stops the
    optimisation after that generation.
  - mpi4py is imported only for distributed runs: importing it initialised MPI in every
    worker of a local run (1.85 s each).
  - Full year, 20 workers: 20 sets 9.0 s (was 17.4; in-process 6.9), 100 sets 36.2 s
    (was 46.0; in-process 34.1). Distributed mode (MPI) checked with the ensemble
    example.
- GOTM's Python I/O costs 2.5× the Fortran I/O for this setup. `gotm.Columns` needs it,
  so batching is slower than single runs here; stepping columns together gains nothing
  in compute for a 1-D setup. So step 2 uses Fortran I/O (`python_io=False`). Step 3
  waits for GOTM's Fortran I/O road in `gotm.Columns` (KB's decision, 2026-12-28; see
  step 3).
- GOTM `0fef8147` (TODO 160) made the Python I/O road about twice as fast. Full year,
  1 worker, results identical on all roads: single run with Fortran I/O 4.7 s, with Python
  I/O 5.6 s (was 11.5), `gotm.Columns` with Python I/O 5.7 s (was 11.5), with Fortran
  I/O 5.1 s. Fortran I/O stays the faster road.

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
- **Restart chains** (`args_per_run`): consecutive `Simulation`s in the worker, each
  with `restart_in` (the previous one's file) and `restart_out`, named by the run's id
  (see 4). No copying of `restart.nc` into work folders. Since TODO 155 the chain is
  bit for bit one continuous run, and GOTM refuses a restart whose time is not
  `time: start`.
- **A run after a run in the same process:** parsac's workers live for the whole
  experiment, and since `67c366aa` that is safe: a run after other runs is bit for bit
  the fresh run (checked, see above). So the runner keeps its worker; no fresh process
  per run.
- **Errors:** a GOTM error (Fortran `stop`) ends the worker process. With the
  `ProcessPoolExecutor` parsac then gets `BrokenProcessPool`; with MPI the job ends.
  The runner records the failing parameter set before the run (in parsac's database), so
  a rerun can skip it. An option runs each evaluation in a child process for isolation.
- **Benchmark:** the nns example, executable against in-process, per run and per
  experiment.

### 3. Many parameter sets in one process (GOTM's TODO 156)

`gotm.Columns` steps many columns together in one process, each bit-identical to a
single run. Since TODO 156 the columns may differ in model parameters too: turbulence
(`turbulence/turb_param/` with `k_min`, `generic/`, `keps/`, `kw/`, coefficients of
`my`, `scnd`, `iw`), mean flow (`bottom/h0b`, `surface/roughness/*`,
`physical_constants/avmol*`, ...), equation of state (`rho0`, `linear/*`) and air-sea
(`surface/fluxes/cd_momentum`, `ch_sensible`, `ce_latent`, heights,
`surface/albedo/constant_value`), as well as input settings and files. Methods, grid and
time stay shared. That is everything the examples vary.

GOTM's API is the shape parsac already has: parsac's `name2value` is
`{"gotm(setup):gotm.yaml:<path>": value}`, and GOTM takes `{"gotm.yaml:<path>": value}`
(the prefix is accepted):

```python
cols = gotm.Columns(base, overrides=[{path: value, ...} for each evaluation],
                    output_ids=[f"_{id}" for id in ids], members_file="members.nc",
                    fortran_io=True)
```

**Fortran I/O (KB's decision, 2026-12-28; GOTM topic `v8/columns-fortran-io`, in
progress):** on the Python road, batching is slower than single runs (the measurement
under step 2). GOTM is adding `gotm.Columns(..., fortran_io=True)` (name may change). It
drives the Fortran driver `gotm_columns`: each column has its own Fortran input
readers, and the output is written in Fortran as **one file with a `column` dimension
and an `id` variable**, with a way to read a member's column by id. No Python input or
output components on that road (parsac needs none). Lakes come with it: hypsometry,
water balance, streams and seepage per column (parsac also calibrates lakes). GOTM
measures single runs against 1, 4 and 16 columns on the bench setup; step 3 starts when
batching pays off.

**Measured on GOTM `d6ce324b` (`python_io=False`, orca, nns one year; results bit for
bit the same):** per member on 1 worker, 16 members: single runs 4.54 s, one
`gotm.Columns` with Fortran I/O 5.05 s. 100 members on 20 workers: parsac today 37.4 s,
in-process single runs 33.4 s, batches of 5 columns 42.0 s. Batching 1-D columns gains
no compute; it costs about 10 %. So batching is **not** a way to speed parsac up. It
remains of use where one process must hold many members (e.g. a coupled or 3-D host),
not for parsac's independent runs.

- A runner option groups the pending evaluations of a generation (optimisation) or a
  sample (sensitivity) into batches of columns. This needs parsac's pool to hand a
  worker several evaluations at once (a `batch_eval` that submits chunks).
- **Fallback:** a batch refused with `gotm.SharedSettingError` (e.g. a parameter that
  switches a method) runs its evaluations one by one; `.paths` names the settings.
  `fabm.yaml:` parameters raise `NotImplementedError` in GOTM for now (and FABM is not
  in `gotm.Columns` yet; CVMix and seagrass neither, they wait for KB): such jobs stay on
  single runs, or on the executable road.
- **Reproducible members:** the members file stores the base YAML and the GOTM version
  once, and each evaluation's varied settings under its id. Today parsac's database keeps
  only the parameter values and a pickled `Simulation` with a relative setup path: no
  YAML, no GOTM version, and row ids in completion order. parsac adds a `member_id`
  column (also on the executable road), equal to the GOTM id, and stores the members
  file's path in its `config` table. `gotm.member_config(file, id)` /
  `gotm.Columns.from_members(file, ids=[id])` then rerun any evaluation, e.g. the best
  of an optimisation.
- **Results:** with `fortran_io` all columns of a batch share one output file. The
  runner hands `OutputExtractor` a view of the file that selects the evaluation's column
  (by its id) on every variable, so the expressions (`temp[:,-1]`, ...) and the
  interpolation to observations work per evaluation as now.

### 4. Large ensembles and restart files

Together with gotm-ensemble's plan (`docs/plan_dispatch.md` in bolding/gotm-ensemble):

- parsac's dispatch (`mpi4py.futures`) stays for runs of one process each;
- evaluations that need several MPI processes (a gotm-ensemble box run, a coupled run)
  need groups of processes per evaluation (couplerkit's task farm, planned there);
- every run gets an id that names its output and restart files (ensemble, member,
  cycle), for restart chains across jobs and for ensemble forecasting. GOTM has what is
  needed: `output_id`, `restart_in`, `restart_out` (per column in `gotm.Columns`;
  `--restart_in/--restart_out` on the executable road), exact continuation (TODO 155),
  and the members file with the configuration under the same id (TODO 156). Restart
  files written before TODO 155 do not continue exactly: chains start fresh.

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
