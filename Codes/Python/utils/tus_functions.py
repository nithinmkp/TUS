import polars as pl
from janitor.polars import clean_names
import polars.selectors as cs

# Activity group labels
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


def build_timeuse_df(personal: pl.LazyFrame) -> pl.LazyFrame:
    df = (
        personal.with_columns(
            hhid=pl.col("fsu_serial_no") + pl.col("sample_hh_no"),
            pid=pl.col("fsu_serial_no")
            + pl.col("sample_hh_no")
            + pl.col("person_serial_no"),
        )
        .with_columns(
            [
                pl.col(["hhid", "pid"]).cast(pl.Int64),
                pl.col(["gender", "marital_status"]).cast(pl.Int32),
                pl.col(
                    [
                        "major_activity_flag",
                        "multiple_activity_flag",
                        "simultaneous_activity_flag",
                    ]
                ).cast(pl.Int32),
                pl.col("nss_region").str.slice(0, 2).cast(pl.Int32).alias("state_code"),
            ]
        )
        .with_columns(
            age=pl.col("age").cast(pl.Int32),
            act_group=pl.col("activity_code_3digit").str.slice(0, 1).cast(pl.Int32),
            weight=(pl.col("mult").cast(pl.Int64)) / 100,
        )
        .with_columns(
            t_from=pl.col("time_from").str.strptime(pl.Time, "%H:%M"),
            t_to=pl.col("time_to").str.strptime(pl.Time, "%H:%M"),
        )
        .with_columns(
            start_min=(
                pl.col("t_from").dt.hour().cast(pl.Int32) * 60
                + pl.col("t_from").dt.minute().cast(pl.Int32)
            ).cast(pl.Int32),
            end_min=(
                pl.col("t_to").dt.hour().cast(pl.Int32) * 60
                + pl.col("t_to").dt.minute().cast(pl.Int32)
            ).cast(pl.Int32),
        )
        .with_columns(
            pl.when(pl.col("end_min") < pl.col("start_min"))
            .then(pl.col("end_min").cast(pl.Int32) + 1440)
            .otherwise(pl.col("end_min"))
            .alias("end_min_adjust")
            .cast(pl.Int32)
        )
        .with_columns(
            (pl.col("end_min_adjust") - pl.col("start_min")).alias("duration_min"),
        )
        .with_columns(
            valid_episode=pl.col("start_min").is_not_null()
            & pl.col("end_min").is_not_null(),
            nslots=(pl.col("duration_min") / 30).cast(pl.Int32),
        )
        .drop(["t_from", "t_to"])
    )

    slot_counts = (
        df.group_by(["pid", "start_min"])
        .agg(pl.len().alias("n_rows_in_slot"))
        .sort(["pid", "start_min"])
    )

    repeated_slots = slot_counts.filter(pl.col("n_rows_in_slot") > 1)

    df_with_overlap = (
        df.join(
            repeated_slots,
            on=["pid", "start_min"],
            how="left",
        )
        .with_columns(pl.col("n_rows_in_slot").fill_null(1).alias("n_rows_in_slot"))
        .with_columns((pl.col("n_rows_in_slot") > 1).alias("has_overlap"))
    )

    df_time = (
        df_with_overlap.select(
            [
                "pid",
                "start_min",
                "duration_min",
                "n_rows_in_slot",
                "multiple_activity_flag",
                "simultaneous_activity_flag",
                "valid_episode",
                "activity_serial_no",
            ]
        )
        .sort("pid", "start_min")
        .with_columns(
            pl.when(pl.col("simultaneous_activity_flag").is_null())
            .then(pl.lit(1))
            .otherwise(pl.col("n_rows_in_slot"))
            .alias("sn_simul")
        )
        .with_columns(duration_adjusted=pl.col("duration_min") / pl.col("sn_simul"))
        .select(["pid", "duration_adjusted", "start_min", "activity_serial_no"])
    )

    final_df = df.join(
        df_time,
        on=["pid", "start_min", "activity_serial_no"],
        how="left",
    )

    return final_df


def build_timeuse_by_state(
    path: str,
    state_codes: list[int] | None = None,
) -> pl.LazyFrame:
    base = pl.scan_csv(path, infer_schema=False).clean_names()
    if state_codes is not None:
        base = base.filter(
            pl.col("nss_region").str.slice(0, 2).cast(pl.Int32).is_in(state_codes)
        )
    return build_timeuse_df(base)


final_32 = build_timeuse_by_state("personal.csv", state_codes=[32])
india_tus = build_timeuse_by_state("personal.csv")


def pivot_timeuse(
    df: pl.LazyFrame | pl.DataFrame,
    time_col: str = "duration_adjusted",
    weight_col: str = "weight",
    group_cols: list[str] = ["gender"],
    value_col: str = "act_group",
    filter_null: bool = True,
) -> pl.DataFrame:
    """
    Pivot to wide person-level format: person x group x value columns.

    Returns: DataFrame with activity minutes in columns.
    """
    # Aggregate + pivot (your corrected groupby)
    if isinstance(df, pl.LazyFrame):
        agg_df = (
            df.group_by(["pid"] + group_cols + [value_col])
            .agg(
                person_time=pl.col(time_col).sum(),
                weight=pl.col(weight_col).first(),
            )
            .collect()
        )
    else:
        agg_df = df.group_by(["pid"] + group_cols + [value_col]).agg(
            person_time=pl.col(time_col).sum(),
            weight=pl.col(weight_col).first(),
        )

    if filter_null:
        agg_df = agg_df.filter(pl.col(value_col).is_not_null())

    wide_df = (
        agg_df.pivot(
            index=["pid"] + group_cols + ["weight"],
            on=value_col,
            values="person_time",
        )
        .fill_null(0)
        .sort("pid")
    )

    return wide_df


def group_proportions(
    wide_df: pl.DataFrame,
    group_cols: list[str] = ["gender"],
    weight_col: str = "weight",
    value_col_label: dict[int, str] | None = None,
) -> list[pl.DataFrame]:
    """
    From wide format → % participation tables (one per group combo).

    Reuses wide_df from pivot_timeuse().
    """
    unique_groups = wide_df.select(group_cols).unique()
    results = []

    for group_row in unique_groups.iter_rows(named=True):
        filter_exprs = [pl.col(col) == group_row[col] for col in group_cols]
        df_g = wide_df.filter(pl.all_horizontal(filter_exprs))

        activity_cols = [
            c for c in wide_df.columns if c not in ["pid"] + group_cols + ["weight"]
        ]

        prop_df = df_g.select(
            [
                (
                    ((pl.col(c) > 0).cast(pl.Int64) * pl.col(weight_col)).sum()
                    / pl.col(weight_col).sum()
                    * 100
                )
                .round(1)
                .alias(c)
                for c in activity_cols
            ]
        ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

        results.append(prop_df)

    prop_df = wide_df.select(
        [
            (
                ((pl.col(c) > 0).cast(pl.Int64) * pl.col(weight_col)).sum()
                / pl.col(weight_col).sum()
                * 100
            )
            .round(1)
            .alias(c)
            for c in activity_cols
        ]
    ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

    results.append(prop_df)
    pivot_list = [
        table.unpivot()
        .head(-1)
        .with_columns(cs.string().cast(pl.Float32))
        .rename({"variable": "Activity Group"})
        .with_columns(pl.col("Activity Group").cast(pl.String))
        .sort("Activity Group")
        .with_columns(
            pl.col("Activity Group").str.slice(0, 1),  # Major group
            (pl.col("value").cast(pl.Float64)).round(1),
        )
        for table in results
    ]
    results = pivot_list[0]
    for i, df in enumerate(pivot_list[1:], 1):
        results = results.join(df, on="Activity Group", how="left", suffix=f"_{i}")

    results = results.with_columns(pl.col("Activity Group").replace(value_col_label))

    return results


def group_activity_time_person(
    wide_df: pl.DataFrame,
    group_cols: list[str] = ["gender"],
    weight_col: str = "weight",
    value_col_label: dict[int, str] | None = None,
) -> list[pl.DataFrame]:
    """
    From wide format → % participation tables (one per group combo).

    Reuses wide_df from pivot_timeuse().
    """
    unique_groups = wide_df.select(group_cols).unique()
    results = []

    for group_row in unique_groups.iter_rows(named=True):
        filter_exprs = [pl.col(col) == group_row[col] for col in group_cols]
        df_g = wide_df.filter(pl.all_horizontal(filter_exprs))

        activity_cols = [
            c for c in wide_df.columns if c not in ["pid"] + group_cols + ["weight"]
        ]

        prop_df = df_g.select(
            [
                (
                    ((pl.col(c)).cast(pl.Int64) * pl.col(weight_col)).sum()
                    / pl.col(weight_col).sum()
                )
                .round(0)
                .alias(c)
                for c in activity_cols
            ]
        ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

        results.append(prop_df)

    prop_df = wide_df.select(
        [
            (
                ((pl.col(c)).cast(pl.Int64) * pl.col(weight_col)).sum()
                / pl.col(weight_col).sum()
            )
            .round(0)
            .alias(c)
            for c in activity_cols
        ]
    ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

    results.append(prop_df)
    pivot_list = [
        table.unpivot()
        .head(-1)
        .with_columns(cs.string().cast(pl.Float32))
        .rename({"variable": "Activity Group"})
        .with_columns(pl.col("Activity Group").cast(pl.String))
        .sort("Activity Group")
        .with_columns(
            pl.col("Activity Group").str.slice(0, 1),  # Major group
            (pl.col("value").cast(pl.Float64)).round(0),
        )
        for table in results
    ]
    results = pivot_list[0]
    for i, df in enumerate(pivot_list[1:], 1):
        results = results.join(df, on="Activity Group", how="left", suffix=f"_{i}")

    results = results.with_columns(pl.col("Activity Group").replace(value_col_label))

    return results


def group_activity_time_participant(
    wide_df: pl.DataFrame,
    group_cols: list[str] = ["gender"],
    weight_col: str = "weight",
    value_col_label: dict[int, str] | None = None,
) -> list[pl.DataFrame]:
    """
    From wide format → % participation tables (one per group combo).

    Reuses wide_df from pivot_timeuse().
    """
    unique_groups = wide_df.select(group_cols).unique()
    results = []

    for group_row in unique_groups.iter_rows(named=True):
        filter_exprs = [pl.col(col) == group_row[col] for col in group_cols]
        df_g = wide_df.filter(pl.all_horizontal(filter_exprs))

        activity_cols = [
            c for c in wide_df.columns if c not in ["pid"] + group_cols + ["weight"]
        ]

        prop_df = df_g.select(
            [
                (
                    ((pl.col(c)) * pl.col(weight_col)).filter(pl.col(c) > 0).sum()
                    / pl.col(weight_col).filter(pl.col(c) > 0).sum()
                )
                .round(0)
                .alias(c)
                for c in activity_cols
            ]
        ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

        results.append(prop_df)

    prop_df = wide_df.select(
        [
            (
                ((pl.col(c)) * pl.col(weight_col)).filter(pl.col(c) > 0).sum()
                / pl.col(weight_col).filter(pl.col(c) > 0).sum()
            )
            .round(0)
            .alias(c)
            for c in activity_cols
        ]
    ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

    results.append(prop_df)
    pivot_list = [
        table.unpivot()
        .head(-1)
        .with_columns(cs.string().cast(pl.Float32))
        .rename({"variable": "Activity Group"})
        .with_columns(pl.col("Activity Group").cast(pl.String))
        .sort("Activity Group")
        .with_columns(
            pl.col("Activity Group").str.slice(0, 1),  # Major group
            (pl.col("value").cast(pl.Float64)).round(0),
        )
        for table in results
    ]
    results = pivot_list[0]
    for i, df in enumerate(pivot_list[1:], 1):
        results = results.join(df, on="Activity Group", how="left", suffix=f"_{i}")

    results = results.with_columns(pl.col("Activity Group").replace(value_col_label))

    return results


def group_proportions(
    wide_df: pl.DataFrame,
    group_cols: list[str] | None = ["gender"],
    weight_col: str = "weight",
) -> list[pl.DataFrame]:
    """
    Compute % with time > 0 in each activity column.

    - group_cols=None:
        overall table (one row).
    - group_cols=['gender']:
        one table per gender.
    - group_cols=['gender','marital_status']:
        one table per (gender, marital_status) combo.
    """

    # Overall (no grouping)
    if group_cols is None:
        activity_cols = [c for c in wide_df.columns if c not in ["pid", weight_col]]
        prop_df = wide_df.select(
            [
                (
                    ((pl.col(c) > 0).cast(pl.Int64) * pl.col(weight_col)).sum()
                    / pl.col(weight_col).sum()
                    * 100
                )
                .round(1)
                .alias(c)
                for c in activity_cols
            ]
        ).with_columns(pl.lit("overall").alias("group"))
        return [prop_df]

    # Identify all group combinations present in the data
    unique_groups = wide_df.select(group_cols).unique().sort(group_cols)

    results = []

    for group_row in unique_groups.iter_rows(named=True):
        # Filter to this specific combination, e.g. gender=1 & marital_status=2
        df_g = wide_df.filter(
            pl.all_horizontal([pl.col(col) == group_row[col] for col in group_cols])
        )

        # Activity columns = everything except pid, weight, and grouping vars
        activity_cols = [
            c for c in wide_df.columns if c not in ["pid", weight_col] + group_cols
        ]

        # Weighted participation %
        prop_df = df_g.select(
            [
                (
                    ((pl.col(c) > 0).cast(pl.Int64) * pl.col(weight_col)).sum()
                    / pl.col(weight_col).sum()
                    * 100
                )
                .round(1)
                .alias(c)
                for c in activity_cols
            ]
        ).with_columns([pl.lit(group_row[col]).alias(col) for col in group_cols])

        results.append(prop_df)

    return results


def tus_cal(
    wide_df: pl.DataFrame,
    measure: str = "per_person",  # "per_person", "per_participant", "participation"
    group_cols: list[str] | None = ["gender"],
    weight_col: str = "weight",
    value_col_label: dict[int, str] | None = None,
) -> pl.DataFrame:
    # 1) Activity columns
    activity_cols = [
        c for c in wide_df.columns if c not in ["pid", weight_col] + (group_cols or [])
    ]

    # 2) Rounding / casting
    def _round_cast(expr: pl.Expr) -> pl.Expr:
        if measure == "participation":
            return expr.round(1).cast(pl.Float64)
        else:
            return expr.fill_nan(0).round(0).cast(pl.Int32)

    # 3) Expressions
    def _exprs():
        if measure == "per_person":
            return [
                _round_cast(
                    (pl.col(c).cast(pl.Float64) * pl.col(weight_col)).sum()
                    / pl.col(weight_col).sum()
                ).alias(c)
                for c in activity_cols
            ]
        elif measure == "per_participant":
            return [
                _round_cast(
                    (pl.col(c).cast(pl.Float64) * pl.col(weight_col))
                    .filter(pl.col(c) > 0)
                    .sum()
                    / pl.col(weight_col).filter(pl.col(c) > 0).sum()
                ).alias(c)
                for c in activity_cols
            ]
        elif measure == "participation":
            return [
                _round_cast(
                    ((pl.col(c) > 0).cast(pl.Float64) * pl.col(weight_col)).sum()
                    / pl.col(weight_col).sum()
                    * 100
                ).alias(c)
                for c in activity_cols
            ]
        else:
            raise ValueError(f"Unknown measure: {measure}")

    # 4) Overall only
    if group_cols is None:
        overall_df = wide_df.select(_exprs())
        result = (
            overall_df.unpivot()
            .rename({"variable": "Activity Group", "value": "overall"})
            .with_columns(pl.col("Activity Group"))
            .sort("Activity Group")
        )
        if value_col_label is not None:
            # LAST step: replace codes by labels; no further casting
            result = result.with_columns(
                pl.col("Activity Group").replace(value_col_label)
            )
        return result

    # 5) With grouping
    unique_groups = wide_df.select(group_cols).unique().sort(group_cols)

    pivot_list: list[pl.DataFrame] = []

    for group_row in unique_groups.iter_rows(named=True):
        df_g = wide_df.filter(
            pl.all_horizontal([pl.col(col) == group_row[col] for col in group_cols])
        )

        stat_df = df_g.select(_exprs()).with_columns(
            [pl.lit(group_row[col]).alias(col) for col in group_cols]
        )

        label = "_".join(f"{k}{group_row[k]}" for k in group_cols)

        p = (
            stat_df.unpivot()
            .filter(pl.col("variable").is_in(activity_cols))
            .with_columns(pl.col("variable"))
            .rename({"variable": "Activity Group", "value": label})
            .sort("Activity Group")
        )
        pivot_list.append(p)

    # Overall if <= 1 grouping variable
    if len(group_cols) <= 1:
        overall_df = wide_df.select(_exprs())
        p_overall = (
            overall_df.unpivot()
            .rename({"variable": "Activity Group", "value": "overall"})
            .with_columns(pl.col("Activity Group"))
            .sort("Activity Group")
        )
        pivot_list.append(p_overall)

    # Join
    result = pivot_list[0]
    for df in pivot_list[1:]:
        result = result.join(df, on="Activity Group", how="left")

    # Ensure codes numeric BEFORE labeling
    result = result.with_columns(pl.col("Activity Group"))

    # LAST: apply labels directly to Activity Group if requested
    if value_col_label is not None:
        result = result.with_columns(pl.col("Activity Group").replace(value_col_label))

    return result
