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
coordinates for mapping.

- **This branch (`main`)** hosts the published dataset only; the pipeline
  that produces it lives across four upstream branches and `development`,
  described below.
- **Dataset:** `data/daioe_scb_years_all_levels_geo.parquet`, 292,446 rows
  × 72 columns, years 2014–2024, 21 counties.
- **Licence:** CC BY 4.0 (data), MIT (pipeline code) — see "Licensing"
  below.

## Pipeline architecture

```mermaid
graph LR
    scb_pull -->|01| daioe_pull -->|02| development -->|04| main
    geo_pull -->|03| development
```

| Branch | Role | Build script | Output |
|---|---|---|---|
| `scb_pull` | Pull raw SCB employment tables | `scripts/pull_merge.py`, `scripts/aggregate.py` | `ssyk12_aggregated_ssyk4_to_ssyk1.parquet` |
| `daioe_pull` | Merge DAIOE exposure scores with SCB employment | `main.py` | `daioe_scb_years_all_levels.parquet` |
| `geo_pull` | Maintain county reference coordinates | `main.py` | `county_coordinates.parquet` |
| `development` | Join geo coordinates onto the daioe/SCB dataset | `daioe-merge-geo` | `data/daioe_scb_years_all_levels_geo.parquet` |
| `main` | Published dataset and the deployed app | None | The parquet, promoted from `development` by `04`; the app files, promoted by `05` |

**Data hand-off:** every stage publishes to the `pipeline-data-latest`
GitHub release and downloads its own inputs from there, rather than
committing data onto a branch. `development` is the one exception, since
`app.py` reads `data/daioe_scb_years_all_levels_geo.parquet` directly.
`04` also re-publishes the current file under a separate, stable
`dataset-latest` release for external consumers; see "Getting the
dataset" below.

**Scheduling:**

- `01` weekly, Mondays at 00:00 UTC, triggers `02` on completion.
- `02` publishes the merged DAIOE/SCB dataset and triggers `04`.
- `03` runs on a push to `geo_pull` or a manual dispatch, publishes the
  county coordinates and triggers `04`; it has no schedule.
- `04` is the only step that joins the coordinates onto the dataset. It
  validates the merged file before publishing, and also runs on a push
  to `development`.

- `05_promote_app.yml` is run on demand. It lints, type checks and tests
  `development`, builds the Docker image and requests the app from it, and
  only then copies the app files to `main` and rebuilds the Space.
- `sync_to_hub.yml` syncs `main` to the Hugging Face Space
  [`ai-econ-lab/daioe-explorer-regions`](https://huggingface.co/spaces/ai-econ-lab/daioe-explorer-regions)
  on a push to `main`, daily, and when `04` or `05` dispatch it.

Workflows `01` to `04` live only on `main`; each keeps a synced copy of
itself on its source branch, so a direct push to
`scb_pull`/`daioe_pull`/`geo_pull`/`development` still triggers that
stage immediately rather than waiting for an upstream trigger.
`04_development_to_main.yml` promotes the dataset parquet. `development` is
the testing bed for the app, which reaches `main` only through `05`.

## Getting the dataset

The published dataset is available as a GitHub release asset:

```bash
gh release download dataset-latest --repo <owner>/<repo> \
  -p 'daioe_scb_years_all_levels_geo.parquet'
```

The column definitions are published next to it as `schema.json`:

```bash
gh release download dataset-latest --repo <owner>/<repo> -p 'schema.json'
```

`dataset-latest` is overwritten on every run, so it is not a fixed
version. Each time the dataset's content changes, the pipeline also keeps
a dated release, `dataset-YYYY-MM-DD`, which later runs do not overwrite;
cite one of those for a fixed version. GitHub shows the file's SHA-256
next to the asset. List them with:

```bash
gh release list --repo <owner>/<repo> | grep 'dataset-2'
```

`<owner>/<repo>` is this repository's own `owner/name` — run
`gh repo view --json nameWithOwner -q .nameWithOwner` from a clone, or
read it off this page's URL. The same file is also committed at
`data/daioe_scb_years_all_levels_geo.parquet` on this branch, for anyone
who'd rather just read it from a clone.

## Data sources

### Employment counts: Statistics Sweden (SCB)

Pulled from SCB's statistics database (table group `AM0208`, occupational
statistics) via the `pyscbwrapper` API client in
`scb_pull/scripts/pull_merge.py`. Three vintages of the underlying SCB
table are combined, since SCB revised its table ID over time:

| Table code | Years covered |
|---|---|
| `YREG60` | up to 2018 |
| `YREG60N` | 2019–2021 |
| `YREG60BAS` | 2020–2024 |

- Where vintages overlap, the more recent table wins (deduped on
  `code_4` × `county_code` × `sex` × `year`).
- Each row is an employment count for a 4-digit SSYK2012 occupation,
  county, sex (men/women) and year.
- National totals, unspecified-occupation rows and municipality-level
  regions are all dropped; only county-level regions remain.

### Breaks in the employment series

- The three tables are not defined identically. SCB titles `YREG60` and
  `YREG60N` "Employees 16-64 years" and `YREG60BAS` just "BAS", with no
  age limit stated in its listing. In the overlap years the pipeline
  keeps `YREG60BAS`, whose totals are 0.5% (2020) and 0.6% (2021) higher
  than `YREG60N`'s (4,300,678 against 4,279,535, and 4,414,890 against
  4,387,071).
- Summed over the SSYK4 rows, employment rises 8.9% from 2022 to 2023
  (4.54 to 4.94 million), inside `YREG60BAS` itself; every other year
  moves between -1.1% and +3.1%.
- The pipeline applies no adjustment, so `chg_*` and `pct_chg_*` for
  windows that span 2019 to 2020 or 2022 to 2023 include these steps.

### AI exposure scores: DAIOE

Sourced from
[`ai-econ-lab/daioe_translations`](https://github.com/ai-econ-lab/daioe_translations)
(`03_translated_files/daioe_ssyk2012_translated.parquet`), which translates
occupational AI-exposure scores onto SSYK2012 4-digit codes, one column
per year per AI application/benchmark domain (prefixed `daioe_`):

`allapps` (combined), `stratgames` (strategic games), `videogames`,
`imgrec` (image recognition), `imgcompr` (image comprehension), `imggen`
(image generation), `readcompr` (reading comprehension), `lngmod`
(language modelling), `translat` (translation), `speechrec` (speech
recognition), `genai` (generative AI).

The pipeline reads the file at a pinned commit of that repository (the
`DAIOE_COMMIT` constant in `daioe_pull/main.py`), not its moving `main`
branch, so new scores enter the dataset when that constant is bumped.

The DAIOE source covers a limited span of years; `daioe_pull/main.py`
extends the series forward to match the latest SCB year by repeating the
last known year's scores unchanged (frozen at their most recent value,
not forecast).

### County coordinates

Compiled manually in `geo_pull/county_coordinates.csv`: one point per
Swedish county (SCB län code `01`–`25`, 21 counties) at that county's
administrative-capital city centre, **not** a computed area centroid.

- Mappings: [SCB, Counties and municipalities in Sweden](https://www.scb.se/en/finding-statistics/regional-statistics/regional-divisions/counties-and-municipalities/),
  cross-checked against Wikipedia's "Counties of Sweden".
- Coordinates: compiled from commonly published city-centre sources
  (Wikipedia, [geodatos.net](https://www.geodatos.net/en/coordinates/sweden)),
  spot-checked August 2026.
- Intentionally approximate, suitable for map markers rather than
  survey-grade geodata; see `geo_pull/README.md` for the full provenance
  note and a pointer to Lantmäteriet if precise centroids are ever
  needed.

## How the merged dataset is built

`daioe_pull/main.py` performs the core merge:

1. Load DAIOE and SCB SSYK12-aggregated employment (both parquet)
   lazily.
2. Compute 1/3/5-year employment changes per occupation/county/sex
   group.
3. Derive SSYK2012 hierarchy codes (`code_1`…`code_4`) from the 4-digit
   DAIOE occupation code.
4. Extend DAIOE years forward to match SCB's latest year (frozen
   scores, see above), filtered to 2014 onward, the first year of
   SSYK2012 publication.
5. Join DAIOE to SCB SSYK4 employment counts, used as aggregation
   weights.
6. Aggregate DAIOE metrics to all four SSYK2012 levels (SSYK1–SSYK4),
   each with a simple mean and an employment-weighted mean, plus a
   within-year percentile rank.
7. Convert weighted percentile ranks into 1–5 exposure-level buckets
   (quintiles).
8. Left-join onto SCB's employment-change table and export.

`development`'s `daioe-merge-geo` then left-joins `county_lat` and
`county_lon` from `county_coordinates.parquet` onto the result,
producing `data/daioe_scb_years_all_levels_geo.parquet`, the file the
Shiny app reads.

## Final dataset schema

`data/daioe_scb_years_all_levels_geo.parquet`: 292,446 rows × 72
columns, years 2014–2024, 21 counties, sex = men/women, `level` ∈
{SSYK1, SSYK2, SSYK3, SSYK4}.

`schema.json` on the `dataset-latest` release is the authoritative
definition of the columns, dtypes, nullability and value ranges; the
pipeline rejects a dataset that differs from it. The table summarises it.

| Column group | Columns | Notes |
|---|---|---|
| Identifiers | `level`, `ssyk_code`, `occupation`, `county_code`, `county`, `sex`, `year` | `ssyk_code` length matches `level` (1–4 digits) |
| Employment | `emp_count`, `chg_1y`/`chg_3y`/`chg_5y`, `pct_chg_1y`/`pct_chg_3y`/`pct_chg_5y`, `weight_sum` | `weight_sum` is a national SSYK4 total, repeated per SSYK code, not county-specific |
| DAIOE (per domain, 11 domains) | `daioe_<domain>_avg`, `daioe_<domain>_wavg` | Simple mean vs. employment-weighted mean across the level's constituent SSYK4 codes |
| DAIOE percentiles | `pctl_daioe_<domain>_avg`, `pctl_daioe_<domain>_wavg` | 0–100, within `year` × `level` |
| DAIOE exposure buckets | `daioe_<domain>_Level_Exposure` | 1 (least exposed)–5 (most exposed), quintiles of the weighted percentile |
| Geography | `county_lat`, `county_lon` | Joined from `county_coordinates.parquet`; see caveats above |

### Missing values

There are no `NaN` or infinite values in the dataset. Missing values
are null:

- `daioe_<domain>_avg`, `daioe_<domain>_wavg`, the matching `pctl_`
  columns and `daioe_<domain>_Level_Exposure` are null where DAIOE has
  no score for any occupation in the group. Six SSYK4 codes (`0110`,
  `0210`, `0310`, `1111`, `3412`, `7133`) have no scores in any domain,
  which leaves SSYK1 group `0` (armed forces) null throughout. DAIOE
  also has no scores for `imgcompr` in 2014 and 2015, or for `imggen`
  and `translat` in 2014, so every row in those domain-years is null.
- `chg_*` and `pct_chg_*` are null where the comparison year falls
  before the start of the series. `pct_chg_*` is also null where the
  comparison year's count is zero.
- An `emp_count` of `0` is the value SCB reports, not a suppressed cell;
  the SCB pull contains no missing counts.

Each release is checked before it is published: no `NaN`/`inf`, unique
keys, 21 counties, contiguous years, no null coordinates, and
percentiles and exposure levels in range.

## Licensing

The published dataset is CC BY 4.0-licensed, matching
`ai-econ-lab/daioe_dataset`; see `data/LICENSE`. Pipeline code is
MIT-licensed; see `LICENSE`.

## Repository layout on this branch

```
.github/workflows/   Pipeline workflows 01 to 05 and sync_to_hub.yml
app.py, src/         The Shiny app (promoted from development by 05)
Dockerfile           Image the Space builds (promoted by 05)
_brand.yml, logos/   App theming and logo (promoted by 05)
pyproject.toml, uv.lock, .python-version   Dependencies (promoted by 05)
data/                daioe_scb_years_all_levels_geo.parquet (promoted from
                      development by 04; also published to the dataset-latest
                      release, see above), sweden_counties.geojson (by 05)
                      LICENSE (CC BY 4.0, data)
LICENSE               MIT, pipeline code
```

The app is developed on `development`, which also holds the tests; see
`development`'s README.
