---
title: DAIOE Regions Explorer
emoji: 🗺️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# AI-SCB Year and Regions

AI occupational exposure (DAIOE) merged with Swedish employment data (SCB),
broken down by SSYK2012 occupation, county, sex and year, with county
coordinates attached for mapping. This branch (`development`) is where the
data pipeline and the app are actively developed; the underlying data
pipeline lives across four upstream branches described below.

## About the app on this branch

The app (Shiny Express, Altair) is a county choropleth coloured by AI exposure
for the chosen DAIOE sub-index, year, sex, SSYK level (1 to 4) and occupation
group. `development` is the testing bed: the app reaches `main`, and the
Hugging Face Space built from it, only through the `05_promote_app` workflow
once the checks pass.

## Pipeline architecture

Data is produced across four branches, each with its own build script and
GitHub Actions workflow, and flows one-way into `development` and then
`main`:

```mermaid
graph LR
    scb_pull -->|01| daioe_pull -->|02| development -->|04| main
    geo_pull -->|03| development
```

| Branch | Role | Build script | Output |
|---|---|---|---|
| `scb_pull` | Pull raw SCB employment tables | `scripts/pull_merge.py`, `scripts/aggregate.py` | `ssyk12_aggregated_ssyk4_to_ssyk1.parquet`, published to the `pipeline-data-latest` release |
| `daioe_pull` | Merge DAIOE exposure scores with SCB employment | `main.py` | `daioe_scb_years_all_levels.parquet`, published to `pipeline-data-latest` |
| `geo_pull` | Maintain county reference coordinates | `main.py` | `county_coordinates.parquet`, published to `pipeline-data-latest` |
| `development` | Join geo coordinates onto the daioe/SCB dataset | `daioe-merge-geo` (`src/daioe_regions/pipeline/merge_geo.py`) | `data/daioe_scb_years_all_levels_geo.parquet` (the only generated file still committed here, since `app.py` reads it directly), also published to `pipeline-data-latest` |
| `main` | Published dataset only | None | `data/daioe_scb_years_all_levels_geo.parquet`, and the same file published to the `dataset-latest` release, plus a dated `dataset-YYYY-MM-DD` release whenever its content changes |

None of the four stages commit their output onto a branch's git tree
any more, other than this branch's one tracked file above. Every stage
publishes to a shared `pipeline-data-latest` GitHub release instead,
downloading its own inputs from there rather than relying on a branch's
tree already having them. The two intermediates this branch's
`merge_geo.py` reads,
`daioe_scb_years_all_levels.parquet` and `county_coordinates.parquet`,
are gitignored here for the same reason; for a local run, fetch them
first:

```bash
gh release download pipeline-data-latest --repo <owner>/<repo> \
  -p 'daioe_scb_years_all_levels.parquet' -p 'county_coordinates.parquet' -D data
```

Workflows chain explicitly: `01` (weekly, Mondays 00:00 UTC) triggers `02`
on completion. `02` and `03` each publish their intermediate to
`pipeline-data-latest` and then trigger `04`, the only place
`merge_geo.py` runs: it joins the latest of both intermediates, runs
`daioe-validate` (`src/daioe_regions/pipeline/validate.py`), and only then commits the tracked parquet and
publishes to `pipeline-data-latest` and `dataset-latest`. `04` also runs
on a push to this branch. `03` has no schedule; it runs on a push to
`geo_pull` or a manual dispatch. All four workflows live only on `main`,
and each keeps a synced copy of itself on its own source branch after
every run, so pushing directly to
`scb_pull`/`daioe_pull`/`geo_pull`/`development` (e.g. a script fix)
still triggers that stage immediately rather than waiting for an
upstream trigger. **Workflow `04_development_to_main.yml`
promotes only the dataset parquet to `main`, not `README.md`, `app.py`,
`_brand.yml`, or the dependency files.** Those stay on `development`;
`main`'s README is maintained independently and describes the dataset
only.

## Data sources

### Employment counts: Statistics Sweden (SCB)

Pulled from SCB's statistics database (table group `AM0208`, occupational
statistics) via the `pyscbwrapper` API client in `scb_pull/scripts/pull_merge.py`.
Three vintages of the underlying SCB table are combined because SCB revised
its table ID over time:

| Table code | Years covered |
|---|---|
| `YREG60` | up to 2018 |
| `YREG60N` | 2019–2021 |
| `YREG60BAS` | 2020–2024 |

Where vintages overlap, rows from the more recent table win (dedup on
`code_4` × `county_code` × `sex` × `year`). Each row is an employment count
for a 4-digit SSYK2012 occupation, county, sex (men/women) and year;
national totals and unspecified-occupation rows are dropped. County-level
(not municipality) regions only.

### Breaks in the employment series

The three tables are not defined identically. SCB titles `YREG60` and
`YREG60N` "Employees 16-64 years" and `YREG60BAS` just "BAS", with no age
limit stated in its listing. In the overlap years the pipeline keeps
`YREG60BAS`, whose totals are 0.5% (2020) and 0.6% (2021) higher than
`YREG60N`'s (4,300,678 against 4,279,535, and 4,414,890 against 4,387,071).

Summed over the SSYK4 rows, employment rises 8.9% from 2022 to 2023 (4.54 to
4.94 million), inside `YREG60BAS` itself; every other year moves between
-1.1% and +3.1%. The pipeline applies no adjustment, so `chg_*` and
`pct_chg_*` for windows that span 2019 to 2020 or 2022 to 2023 include these
steps.

`scb_pull` logs a warning, and a GitHub Actions annotation, when SCB's
`AM0208M` folder holds a table that `TABLE_SPECS` does not fetch, which is how
a newer vintage would show up.

### AI exposure scores: DAIOE

Sourced from
[`ai-econ-lab/daioe_translations`](https://github.com/ai-econ-lab/daioe_translations)
(`03_translated_files/daioe_ssyk2012_translated.parquet`), which translates
occupational AI-exposure scores onto SSYK2012 4-digit codes. Scores are
provided per year and per AI application/benchmark domain (columns prefixed
`daioe_`):

`allapps` (combined), `stratgames` (strategic games), `videogames`,
`imgrec` (image recognition), `imgcompr` (image comprehension), `imggen`
(image generation), `readcompr` (reading comprehension), `lngmod`
(language modelling), `translat` (translation), `speechrec` (speech
recognition), `genai` (generative AI).

The pipeline reads the file at a pinned commit of that repository (the
`DAIOE_COMMIT` constant in `daioe_pull/main.py`), not its moving `main`
branch, so new scores enter the dataset when that constant is bumped.

The DAIOE source only covers a limited span of years; `daioe_pull/main.py`
extends the series forward to match the latest SCB year by repeating the
last known year's occupation-level scores unchanged (scores are frozen at
their most recent value, not forecast).

### County coordinates

Compiled manually in `geo_pull/county_coordinates.csv`: one point per
Swedish county (SCB län code `01`–`25`, 21 counties) at that county's
administrative-capital city centre, **not** a computed area centroid.
County/capital mappings come from
[SCB, Counties and municipalities in Sweden](https://www.scb.se/en/finding-statistics/regional-statistics/regional-divisions/counties-and-municipalities/),
cross-checked against Wikipedia's "Counties of Sweden"; coordinates were
compiled from commonly published city-centre coordinates (e.g. Wikipedia,
[geodatos.net](https://www.geodatos.net/en/coordinates/sweden)), spot-checked
August 2026. This is intentionally approximate and suitable for map
markers, not survey-grade geodata; see `geo_pull/README.md` for the full
provenance note and a pointer to Lantmäteriet if precise centroids are ever
needed.

## How the merged dataset is built

`daioe_pull/main.py` performs the core merge:

1. Load DAIOE and SCB SSYK12-aggregated employment (both parquet) lazily.
2. Compute 1/3/5-year employment changes per occupation/county/sex group.
3. Derive SSYK2012 hierarchy codes (`code_1`…`code_4`) from the 4-digit
   DAIOE occupation code.
4. Extend DAIOE years forward to match SCB's latest year (frozen scores,
   see above), filtered to 2014 onward (first year of SSYK2012 publication).
5. Join DAIOE to SCB SSYK4 employment counts, used as aggregation weights.
6. Aggregate DAIOE metrics to all four SSYK2012 levels (SSYK1–SSYK4), each
   with both a simple mean and an employment-weighted mean, plus a
   within-year percentile rank for each metric.
7. Convert weighted percentile ranks into 1–5 exposure-level buckets
   (quintiles) per metric.
8. Left-join onto SCB's employment-change table and export.

`development`'s `daioe-merge-geo` then left-joins `county_lat`/`county_lon`
from `county_coordinates.parquet` onto the result, producing
`data/daioe_scb_years_all_levels_geo.parquet`, the file the Shiny app reads.

## Final dataset schema

`data/daioe_scb_years_all_levels_geo.parquet`: 292,446 rows × 72 columns,
years 2014–2024, 21 counties, sex = men/women, `level` ∈
{SSYK1, SSYK2, SSYK3, SSYK4}.

The columns, dtypes, nullability and value ranges are defined in
`src/daioe_regions/schema.py`, and `daioe-validate` rejects a dataset that
differs from it, including any added or missing column. `daioe-schema` writes the
same definition as `schema.json`, which `04` publishes on the dataset releases.

| Column group | Columns | Notes |
|---|---|---|
| Identifiers | `level`, `ssyk_code`, `occupation`, `county_code`, `county`, `sex`, `year` | `ssyk_code` length matches `level` (1–4 digits) |
| Employment | `emp_count`, `chg_1y`/`chg_3y`/`chg_5y`, `pct_chg_1y`/`pct_chg_3y`/`pct_chg_5y`, `weight_sum` | `weight_sum` is a national SSYK4 total, repeated per SSYK code, not county-specific; `pct_chg_*` are percentages (-100 means all jobs lost), not fractions |
| DAIOE (per domain, 11 domains) | `daioe_<domain>_avg`, `daioe_<domain>_wavg` | Simple mean vs. employment-weighted mean across the level's constituent SSYK4 codes |
| DAIOE percentiles | `pctl_daioe_<domain>_avg`, `pctl_daioe_<domain>_wavg` | 0–100, within `year` × `level` |
| DAIOE exposure buckets | `daioe_<domain>_Level_Exposure` | 1 (least exposed) – 5 (most exposed), quintiles of the weighted percentile |
| Geography | `county_lat`, `county_lon` | Joined from `county_coordinates.parquet`; see caveats above |

### Missing values

There are no `NaN` or infinite values in the dataset. Missing values are
null:

- `daioe_<domain>_avg`, `daioe_<domain>_wavg`, the matching `pctl_` columns
  and `daioe_<domain>_Level_Exposure` are null where DAIOE has no score for
  any occupation in the group. Six SSYK4 codes (`0110`, `0210`, `0310`,
  `1111`, `3412`, `7133`) have no scores in any domain, which leaves SSYK1
  group `0` (armed forces) null throughout. DAIOE also has no scores for
  `imgcompr` in 2014 and 2015, or for `imggen` and `translat` in 2014, so
  every row in those domain-years is null.
- `chg_*` and `pct_chg_*` are null where the comparison year falls before
  the start of the series. `pct_chg_*` is also null where the comparison
  year's count is zero.
- An `emp_count` of `0` is the value SCB reports, not a suppressed cell; the
  SCB pull contains no missing counts.

`daioe-validate` checks these properties (no `NaN`/`inf`, unique keys,
21 counties, contiguous years, no null coordinates, percentiles and
exposure levels in range) on the merged file in `04`, before anything is
committed or published.

## Running the app locally

```bash
uv sync
uv run shiny run app.py
```

The Docker image the Space builds can be run the same way:

```bash
docker build -t daioe-regions .
docker run -p 7860:7860 daioe-regions
```

## Development

```bash
uv run pytest                          # tests
uv run ruff check app.py src tests     # lint
uv run ruff format app.py src tests    # format
uv run ty check                        # types
```

`.github/workflows/tests.yml` runs the same four checks on every push and pull
request to `development`. One test requires `development`'s copy of workflow `04`
to equal `origin/main`'s, so edit `main` first. `data/sweden_counties.geojson` is rebuilt with
`uv run --group boundaries python -m daioe_regions.pipeline.build_boundaries`.

## Licensing

Code (`app.py`, `src/`, `tests/`, `_brand.yml`) is MIT-licensed; see `LICENSE`. The
published dataset under `data/` is CC BY 4.0-licensed; see `data/LICENSE`.
This matches the licensing of `ai-econ-lab/daioe_translations` (MIT) and
`ai-econ-lab/daioe_dataset` (CC BY 4.0).

## Repository layout on this branch

```
app.py                        Shiny Express UI and reactive wiring
src/daioe_regions/config.py   Constants as frozen dataclasses (paths, labels, map style, rules)
src/daioe_regions/schema.py   Typed dataset schema (columns, dtypes, nullability, ranges)
src/daioe_regions/data.py     Data loading and polars aggregations
src/daioe_regions/charts.py   Altair chart builders
src/daioe_regions/pipeline/   merge_geo, validate, export_schema and build_boundaries steps
tests/                        pytest suite (synthetic fixtures, the tracked dataset, a live app session)
_brand.yml                    App theming (AI-Econ Lab brand, shared with the org's other apps)
logos/lab.svg                 Lab logo used by _brand.yml
LICENSE                       MIT (code)
data/                         daioe_scb_years_all_levels_geo.parquet (promoted from development)
data/LICENSE                  CC BY 4.0 (data)
pyproject.toml, uv.lock, .python-version
```

`_brand.yml` and `logos/lab.svg` are synced automatically from
[`ai-econ-lab/brand`](https://github.com/ai-econ-lab/brand), the lab's
canonical brand source, by `.github/workflows/sync_brand.yml` (daily, and
on demand). Do not hand-edit them here; edit the canonical repo instead,
or the next sync will overwrite local changes.
