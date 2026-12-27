---
title: DAIOE Regions Explorer
emoji: 🗺️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# DAIOE Regions Explorer: Swedish Counties

```mermaid
flowchart TB
    accTitle: How the data and the app are updated
    accDescr: SCB employment, DAIOE scores and county coordinates go through a weekly pipeline of four steps. If the data changed, the result is saved in the data folder and published as a dated release. The data and the app code are tested and then sent to the live app on Hugging Face.

    employment["SCB employment"]:::data
    scores["DAIOE scores"]:::data
    points["County coordinates"]:::data

    subgraph pipeline["pipeline.yml, every Monday"]
        direction LR
        scb["pipeline/scb<br/>download employment"]:::step --> daioe["pipeline/daioe<br/>add AI scores"]:::step --> geo["pipeline/geo<br/>add coordinates"]:::step --> validate["pipeline/validate.py<br/>check the data"]:::step
    end

    dataset["data/<br/>the app's dataset"]:::data
    code["app.py, src/<br/>the app's code"]:::data
    release["Dated release<br/>for download"]:::result

    subgraph deploy["sync_to_hub.yml, on every change to main and daily"]
        direction LR
        tests["tests.yml<br/>run all tests"]:::step --> sync["copy the app to<br/>Hugging Face"]:::step
    end

    app["Live app"]:::result

    employment --> pipeline
    scores --> pipeline
    points --> pipeline
    pipeline -->|if the data changed| release
    pipeline -->|if the data changed| dataset
    dataset --> deploy
    code --> deploy
    deploy --> app

    classDef data fill:#e4e4e4,stroke:#4e4e4e,color:#1a1a1a
    classDef step fill:#ffffff,stroke:#4e4e4e,color:#1a1a1a
    classDef result fill:#dccfe9,stroke:#6a408d,color:#1a1a1a
    style pipeline fill:none,stroke:#7e7e7e
    style deploy fill:none,stroke:#7e7e7e
    linkStyle default stroke:#7e7e7e
```

Gray boxes are data and code, white boxes are steps, and purple boxes are what users see.

A map of how exposed the workforce in each Swedish county is to AI. It combines yearly employment by occupation, county and sex with AI exposure scores, for occupations at all four SSYK 2012 levels. The dataset behind the map can be downloaded below.

**[Open the app](https://ai-econ-lab-daioe-explorer-regions.hf.space)**

## Data

| Source | Content |
| --- | --- |
| [Swedish Occupational Register, SCB](https://www.scb.se/en/finding-statistics/statistics-by-subject-area/labour-market/labour-force-supply/the-swedish-occupational-register-with-statistics/) | Yearly employment by occupation, county and sex, and nationally by occupation, age and sex |
| [DAIOE](https://ai-econlab.com/daioe/), from [daioe_translations](https://github.com/ai-econ-lab/daioe_translations) | AI exposure scores by occupation and year, for 9 AI applications and 2 combined measures |
| [County coordinates](pipeline/geo/README.md) | One map point per county |

Download the newest files:

| File | Content |
| --- | --- |
| [daioe_scb_years_all_levels_geo.parquet](https://github.com/ai-econ-lab/AI_Econ_daioe_years_regions/releases/latest/download/daioe_scb_years_all_levels_geo.parquet) | Regional data: occupation, county, sex and year |
| [daioe_scb_national_age.parquet](https://github.com/ai-econ-lab/AI_Econ_daioe_years_regions/releases/latest/download/daioe_scb_national_age.parquet) | National data: occupation, age, sex and year. SCB publishes age by county only for 3-digit occupations, not for 4-digit ones. |
| [schema.json](https://github.com/ai-econ-lab/AI_Econ_daioe_years_regions/releases/latest/download/schema.json) | Columns, types and value ranges of the regional file |

Each version is a dated release, `regional-employment-ai-exposure-YYYY-MM-DD-HHMM` (UTC), on the [releases page](https://github.com/ai-econ-lab/AI_Econ_daioe_years_regions/releases). A dated release never changes, so cite its date and time when you use the data.

## Notes on the data

**SCB tables.** Regional employment comes from three SCB tables: `YREG60` (2014 to 2018), `YREG60N` (2019 to 2021) and `YREG60BAS` (from 2020). Where they overlap, the newer table is used. Workers with an unknown occupation are not included. The regional file also leaves out workers with an unknown county; the national file includes them.

**Breaks in the employment series.** The data is not adjusted for these breaks. Employment changes (`chg_*`, `pct_chg_*`) that span them include the jump.

- **2019 to 2020:** the source changes from `YREG60N` to `YREG60BAS`, which is based on a different SCB register. In the years covered by both, `YREG60BAS` has higher totals: 0.5% in 2020 and 0.6% in 2021.
- **2022 to 2023:** total employment rises by 8.9%, from 4.54 to 4.94 million. Most of this is not real growth. From 2023, SCB covers ages 16 to 69 instead of 16 to 64, and estimates occupations that were missing before. Workers with an unknown occupation fell from about 258,000 to 27,000.
- **2023 to 2024:** workers with an unknown county rose from about 5,000 to 36,000, so the changes by county are too low overall. In a few occupations the share is large: 69% of well drillers (`8113`) have no county in 2024.

The other yearly changes in total employment from 2014 to 2022 are between -1.1% and 3.1%.

**AI exposure scores.** Scores are set by occupation and year, so an occupation has the same score in every county. After the last year of DAIOE scores, that year's scores are repeated up to the latest SCB year. They are not forecasts.

**Score names.** Each score column contains one of these names: `allapps` (all applications combined), `genai` (generative AI), `lngmod` (language modeling), `readcompr` (reading comprehension), `translat` (translation), `speechrec` (speech recognition), `imgrec` (image recognition), `imggen` (image generation), `imgcompr` (image comprehension), `stratgames` (strategy games) and `videogames` (video games).

**Averages and weights.** Columns ending in `_avg` are simple averages over the 4-digit occupations in a group. Columns ending in `_wavg` are weighted by national employment. `weight_sum` is the national employment in the occupation group that year, both sexes together. It repeats on every county row, so do not add it up across counties.

**Missing values.** Missing values are null.

- Six occupations have no DAIOE scores: `0110`, `0210`, `0310`, `1111`, `3412` and `7133`. The whole armed forces group (`0`) therefore has none.
- DAIOE has no scores for image comprehension in 2014 and 2015, or for image generation and translation in 2014.
- Employment changes are null when the comparison year is before 2014. Percentage changes are also null when employment in the comparison year was zero.
- An employment count of zero is a value reported by SCB, not a hidden or missing number.

**County points.** `county_lat` and `county_lon` mark the center of each county's capital city, not the center of the county's area. They are approximate and meant for map markers.

## Development

The project uses [uv](https://docs.astral.sh/uv/).

```bash
# Run the app
uv run shiny run app.py --reload

# Run the tests: the app, then the pipeline
uv run pytest
uv run --directory pipeline pytest

# Lint and format
uv run ruff check .
uv run ruff format .

# Rebuild the data, saved in pipeline/data/
uv run --directory pipeline python main.py
```

## How the repository is set up

- **Data:** every Monday at 00:00 UTC, and when `pipeline/` changes, `pipeline.yml` rebuilds the data and checks it. If the data changed, it updates `data/` and publishes a new release.
- **App:** every change to `main` is tested and then sent to the [Hugging Face Space](https://huggingface.co/spaces/ai-econ-lab/daioe-explorer-regions). To change something, open a pull request to `main`.
- **Look:** `sync_brand.yml` copies the lab's colors and logo from [ai-econ-lab/brand](https://github.com/ai-econ-lab/brand) every day. They reach the live app with the daily deployment. Make changes there, not in `_brand.yml`.

| Folder | Content |
| --- | --- |
| `app.py`, `src/` | The Shiny app |
| `data/` | The dataset the app reads, updated automatically, and the county boundaries for the map (from Natural Earth) |
| `pipeline/` | A separate uv project that builds the data; `main.py` runs the three stages |
| `pipeline/scb/` | First stage: downloads employment from SCB, by region and nationally by age |
| `pipeline/daioe/` | Second stage: adds the AI exposure scores and employment changes |
| `pipeline/geo/` | Third stage: adds the county coordinates |
| `pipeline/schema.py` | Defines the columns of the regional file |
| `pipeline/validate.py`, `pipeline/checks/` | Checks new data has to pass |
| `tests/`, `pipeline/tests/` | Tests for the app and for the pipeline |

## License

The data is licensed under [CC BY 4.0](data/LICENSE) and the code under [MIT](LICENSE).

Developed by the [AI-Econ Lab](https://ai-econlab.com).
