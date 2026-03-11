# 0. Path setup FIRST (before any imports)
from pathlib import Path
import sys

sys.path.insert(0, str(Path("Codes/Python").resolve()))  # Parent of utils/

# 1. Third-party imports (alphabetical)
import polars as pl
from janitor.polars import clean_names
import polars.selectors as cs
from great_tables import GT

# 2. Local imports
import utils.tus_calculations as tus_calcs

# Paths
raw = Path("Data/raw")

# create TUS india data
india_df = tus_calcs.build_timeuse_by_state(raw / "personal.csv")
india_gender_marital_df = tus_calcs.pivot_timeuse(
    india_df, group_cols=["gender", "marital_status"]
)
india_gender_df = tus_calcs.pivot_timeuse(india_df, group_cols=None)


actgrp_lbl = {
    "1": "Employment and related activities",
    "2": "Production of goods for own final use",
    "3": "Unpaid domestic services for household and family members",
    "4": "Unpaid caregiving services for household and family members",
    "5": "Unpaid volunteer, trainee and other unpaid work",
    "6": "Learning",
    "7": "Socializing and communication, community participation and religious practice",
    "8": "Culture, leisure, mass media and sports practices",
    "9": "Self-care and maintenance",
}

gender_lbl = {"1": "Male", "2": "Female", "3": "Transgender"}
marital_lbl = {
    "1": "Never Married",
    "2": "Currently Married",
    "3": "Widowed",
    "4": "Divorsed",
}
labels = [gender_lbl, marital_lbl]
india_gender_marital_tus = tus_calcs.tus_stats(
    india_gender_marital_df,
    group_cols=["gender", "marital_status"],
    value_col_label=actgrp_lbl,
    measure="participation",
)


test_df = tus_calcs.tus_stats_group(
    wide_df=india_gender_marital_df,
    group_cols=["gender", "marital_status"],
    measure="participation",
    group_col_label=labels,
    value_col_label=actgrp_lbl,
)

test_df2 = tus_calcs.tus_stats_group(
    wide_df=india_gender_df, measure="participation", group_cols=None
)
