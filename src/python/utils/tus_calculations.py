# Imports
import polars as pl
from janitor.polars import clean_names
import polars.selectors as cs

# Functions


def build_timeuse_df(personal: pl.LazyFrame) -> pl.LazyFrame:
    df = (
        personal.with_columns(
            pl.col(["gender", "marital_status"]).cast(pl.Int32),
            pl.col(
                [
                    "major_activity_flag",
                    "multiple_activity_flag",
                    "simultaneous_activity_flag",
                ]
            ).cast(pl.Int32),
            pl.col("nss_region").str.slice(0, 2).cast(pl.Int32).alias("state_code"),
            hhid=pl.col("fsu_serial_no") + pl.col("sample_hh_no"),
            pid=pl.col("fsu_serial_no")
            + pl.col("sample_hh_no")
            + pl.col("person_serial_no"),
            age=pl.col("age").cast(pl.Int32),
            act_group=pl.col("activity_code_3digit").str.slice(0, 1).cast(pl.Int32),
            weight=(pl.col("mult").cast(pl.Int64)) / 100,
            t_from=pl.col("time_from").str.strptime(pl.Time, "%H:%M"),
            t_to=pl.col("time_to").str.strptime(pl.Time, "%H:%M"),
            highest_education=pl.col("highest_education").cast(pl.Int32),
        )
        .with_columns(
            pl.col(["hhid", "pid"]).cast(pl.Int64),
            pl.when(pl.col("age") <= 14)
            .then(pl.lit(1))
            .when((pl.col("age") >= 15) & (pl.col("age") <= 29))
            .then(pl.lit(2))
            .when((pl.col("age") >= 30) & (pl.col("age") <= 59))
            .then(pl.lit(3))
            .when(pl.col("age") >= 60)
            .then(pl.lit(4))
            .otherwise(None)
            .alias("age_group")
            .cast(pl.Int32),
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
        .drop(
            [
                "t_from",
                "t_to",
                "schedule_id",
                "fsu_serial_no",
                "schedule",
                "survey_year",
                "nss_region",
                "stratum",
                "sub_stratum",
                "sub_round",
                "fod_sub_region",
                "sample_hh_no",
                "person_serial_no",
            ]
        )
        .select(["hhid", "pid", pl.exclude("hhid", "pid")])
    )

    slot_counts = (
        df.group_by(["pid", "start_min"])
        .agg(pl.len().alias("n_rows_in_slot"))
        .sort(["pid", "start_min"])
    ).filter(pl.col("n_rows_in_slot") > 1)

    df_with_overlap = (
        df.join(
            slot_counts,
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
        .with_columns(
            duration_adjusted=pl.col("duration_min") / pl.col("sn_simul").cast(pl.Int32)
        )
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


def pivot_timeuse(
    df: pl.LazyFrame | pl.DataFrame,
    time_col: str = "duration_adjusted",
    weight_col: str = "weight",
    group_cols: list[str] | None = ["gender"],
    value_col: str = "act_group",
    filter_null: bool = True,
) -> pl.DataFrame:
    """
    Pivot to wide person-level format: person x group x value columns.
    """

    # normalize
    lf = df.lazy() if isinstance(df, pl.DataFrame) else df

    if group_cols is not None:
        keys = ["pid"] + group_cols + [value_col]
        index_cols = ["pid"] + group_cols + [weight_col]
    else:
        keys = ["pid", value_col]
        index_cols = ["pid", weight_col]

    agg_df = lf.group_by(keys).agg(
        person_time=pl.col(time_col).sum(),
        weight=pl.col(weight_col).first(),
    )

    if filter_null:
        agg_df = agg_df.filter(pl.col(value_col).is_not_null())

    agg_df = agg_df.sort(value_col).collect()

    wide_df = (
        agg_df.pivot(
            index=index_cols,
            on=value_col,
            values="person_time",
        )
        .fill_null(0)
        .sort("pid")
    )

    return wide_df


def tus_stats_loop(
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


def tus_stats_group(
    wide_df: pl.DataFrame,
    measure: str = "per_person",  # "per_person", "per_participant", "participation"
    group_cols: list[str] | None = ["gender"],
    weight_col: str = "weight",
    value_col_label: dict[int, str] | None = None,
    group_col_label: list[dict[int, str]] | None = None,
) -> pl.DataFrame:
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

    grouped_result = (
        (wide_df.group_by(group_cols).agg(_exprs()).unpivot(index=group_cols))
        .with_columns(pl.col("variable").cast(pl.Int32))
        .with_columns(pl.col(["gender", "marital_status", "variable"]).cast(pl.String))
    )

    if group_col_label is not None and group_cols is not None:
        for col, mapping in zip(group_cols, group_col_label):
            grouped_result = grouped_result.with_columns(
                pl.col(col).cast(pl.String).replace(mapping)
            )
    if value_col_label is not None:
        grouped_result = grouped_result.with_columns(
            pl.col("variable").cast(pl.String).replace(value_col_label)
        )
    grouped_result = grouped_result.pivot(index="variable", on=group_cols).select(
        "variable",
        cs.matches(r'^\{\s*"Male"'),  # all Male columns
        cs.matches(r'^\{\s*"Female"'),  # all Female columns
        cs.matches(r'^\{\s*"Transgender"'),
    )

    return grouped_result


def compute_time_poverty(
    tus_df: pl.LazyFrame | pl.DataFrame,
    TA_abs_threshold: int = 240,  # 4 hours/day
    rel_frac: float = 0.6,  # 60% of median TA
) -> pl.DataFrame:
    """
    Input: long TUS DF with columns:
        pid, age, act_group (1..9), duration_adjusted (minutes)
    Output: wide person DF with act1..act9, TN, TC, TL, TA,
            time_poor_TA_abs, time_poor_TA_rel
    """

    lf = tus_df.lazy() if isinstance(tus_df, pl.DataFrame) else tus_df

    # 1) Wide person × act_group minutes
    wide = (
        lf.drop_nulls(subset=["act_group"])
        .pivot(
            on="act_group",
            on_columns=[1, 2, 3, 4, 5, 6, 7, 8, 9],
            index="pid",
            values="duration_adjusted",
            aggregate_function="sum",
        )
        .fill_null(0)
        .rename({str(i): f"act{i}" for i in range(1, 10)})
        .with_columns([pl.col(f"act{i}").cast(pl.Int32) for i in range(1, 10)])
    )

    # 2) Join age
    wide = wide.join(
        lf.select(["pid", "age"]).unique(),
        on="pid",
        how="left",
    )

    # 3) TN, learning split, TC, TL, TA
    wide = (
        wide.with_columns(
            [
                pl.col("act9").alias("TN"),
                # Learning: committed for 6–14, discretionary otherwise (your choice)
                pl.when((pl.col("age") >= 6) & (pl.col("age") <= 14))
                .then(pl.col("act6"))
                .otherwise(0)
                .alias("T_learn_committed"),
                pl.when((pl.col("age") >= 6) & (pl.col("age") <= 14))
                .then(0)
                .otherwise(pl.col("act6"))
                .alias("T_learn_discr"),
            ]
        )
        .with_columns(
            [
                (
                    pl.col("act1")  # employment
                    + pl.col("act2")  # own-use production
                    + pl.col("act3")  # unpaid domestic
                    + pl.col("act4")  # unpaid caregiving
                    + pl.col("act5")  # unpaid volunteer/trainee
                    + pl.col("T_learn_committed")
                ).alias("TC"),
                (
                    pl.col("act7")  # social/community/religion
                    + pl.col("act8")  # culture/leisure/mass media/sports
                    + pl.col("T_learn_discr")
                ).alias("TL"),
            ]
        )
        .with_columns((1440 - pl.col("TN") - pl.col("TC")).alias("TA"))
    )

    # 4) Absolute TA-based time poverty
    wide = wide.with_columns(
        (pl.col("TA") < TA_abs_threshold).cast(pl.Int8).alias("time_poor_TA_abs")
    )

    # 5) Relative TA-based time poverty: 60% of median TA (overall)
    TA_median = wide.select(pl.col("TA").median().alias("TA_median")).collect().item()

    wide = wide.with_columns(
        (pl.col("TA") < rel_frac * TA_median).cast(pl.Int8).alias("time_poor_TA_rel")
    )

    return wide.collect()
