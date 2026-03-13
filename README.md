# India Time Use Survey (TUS) Analysis

Analysis of the **India Time Use Survey 2024** (MOSPI), examining participation rates, time allocation by gender/marital status, and time poverty.

## Repository Structure

```
TUS/
├── data/                    # NOT tracked in git (see .gitignore)
│   ├── raw/                 # Original microdata (tus106PER.dta, personal.csv)
│   ├── intermediate/        # Intermediate processed files
│   └── clean/               # Final cleaned datasets
│
├── src/
│   ├── python/
│   │   ├── utils/           # Shared library functions
│   │   │   ├── tus_calculations.py   # Core build/pivot/stats functions
│   │   │   └── tus_functions.py      # Legacy utility functions
│   │   └── scripts/         # Analysis scripts (run from project root)
│   │       ├── tus_agg.py            # Main aggregation pipeline
│   │       ├── tus_calc_new.py       # Participation/time tables
│   │       ├── time.py               # Time allocation analysis
│   │       └── participation.py      # Participation rate analysis
│   ├── r/
│   │   ├── functions/
│   │   │   └── functions.R           # R utility functions (add_ids, adjust_times, etc.)
│   │   └── scripts/
│   │       ├── 01-dataloading.R      # Main R data pipeline
│   │       ├── data_convert.R        # Data format conversion
│   │       └── plot1.R               # Visualisation
│   └── stata/
│       └── scripts/
│           └── 01-do.do              # Stata analysis
│
├── outputs/
│   ├── figures/             # Generated plots/charts
│   └── tables/              # Generated tables (Word, Excel, PDF)
│
├── docs/
│   ├── poster.typ           # Typst poster source
│   ├── poster.pdf           # Compiled poster
│   └── codebook.xlsx        # Variable codebook
│
├── pyproject.toml           # Python project (uv/pip)
├── uv.lock
├── renv.lock                # R environment lockfile
└── README.md
```

## Data

Source: [India Time Use Survey 2024](https://mospi.gov.in/time-use-survey) (MOSPI)

Raw data files are **not tracked in git**. Place them in `data/raw/`:
- `tus106PER.dta` — Person-level Stata file
- `personal.csv` — Person-level CSV export

## Setup

### Python
```bash
uv sync          # or: pip install -e .
```

### R
```r
renv::restore()
```

## Running the Analysis

All scripts are designed to be run from the **project root** (`D:\TUS`):

```bash
# Python – main aggregation
python src/python/scripts/tus_agg.py

# Python – participation rates and time tables
python src/python/scripts/tus_calc_new.py
```

```r
# R – full data pipeline
source("src/r/scripts/01-dataloading.R")
```

## Key Outputs

| Statistic | Description |
|---|---|
| Participation rate | % of population with >0 min in each activity, by gender |
| Avg time per person | Weighted mean minutes/day across all persons |
| Avg time per participant | Weighted mean minutes/day for participants only |
| Time poverty | Share with available time < 240 min/day (Harvey-Mukhopadhyay) |
