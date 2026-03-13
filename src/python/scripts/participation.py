import polars as pl
import janitor.polars

df = pl.scan_csv("data/raw/personal.csv", infer_schema=False).clean_names()

df = (
    df.with_columns(hhid=pl.col("fsu_serial_no") + pl.col("sample_hh_no"))
    .with_columns(pid=pl.col("hhid") + pl.col("person_serial_no"))
    .with_columns(
        [
            pl.col(["hhid", "pid"]).cast(pl.Int64),
            pl.col(["marital_status", "gender"]).cast(pl.Categorical),
            pl.col(
                [
                    "major_activity_flag",
                    "multiple_activity_flag",
                    "simultaneous_activity_flag",
                ]
            )
            .cast(pl.Int32)
            .cast(pl.Boolean),
        ]
    )
    .with_columns(
        age=pl.col("age").cast(pl.Int32),
        act_group=pl.col("activity_code_3digit").str.slice(0, 1).cast(pl.Int32),
        weight=(pl.col("mult").cast(pl.Int64)) / 100,
    )
).collect()

total_people = (
    df.filter(pl.col("pid").is_not_null()).select(pl.col("pid").n_unique()).item()
)


counts_long = (
    df.filter(pl.col("pid").is_not_null() & pl.col("act_group").is_not_null())
    .group_by(["pid", "act_group"])
    .agg(pl.len().alias("activity_count"))
    .sort(["pid", "act_group"])
)

df_wide = counts_long.pivot(
    index="pid",
    on="act_group",
    values="activity_count",  # sum slots if multiple per pid/act_group
).fill_null(0)


prop_summary = df_wide.select(
    [
        pl.col(c).gt(0).mean().mul(100).round(2).alias(c)
        for c in df_wide.columns
        if c != "pid"
    ]
)

prop_long = prop_summary.unpivot()  # unweighted


pid_weights = df.select(["pid", "weight"]).unique(subset="pid")

df_wide_weighted = df_wide.join(pid_weights, on="pid")

prop_summary_weighted = df_wide_weighted.select(
    [
        (
            (pl.col(c).gt(0) * pl.col("weight")).sum() / pl.col("weight").sum() * 100
        ).alias(c)
        for c in df_wide.columns
        if c != "pid"
    ]
)

prop_summary_weighted.unpivot()  # weighted Total of Table 1


counts_long_gender = (
    df.filter(pl.col("pid").is_not_null() & pl.col("act_group").is_not_null())
    .group_by(["pid", "gender", "act_group"])  # ADD gender
    .agg(pl.len().alias("activity_count"))
    .sort(["gender", "pid", "act_group"])
)


df_wide_gender = counts_long_gender.pivot(
    index=["pid", "gender"],  # Composite index
    on="act_group",
    values="activity_count",
    aggregate_function="sum",
).fill_null(0)

pid_weights_gender = df.select(["pid", "gender", "weight"]).unique(
    subset=["pid", "gender"], keep="first"
)
df_wide_gender_w = df_wide_gender.join(pid_weights_gender, on=["pid", "gender"])


results = []

for g in ["1", "2"]:  # String categories for Categorical
    df_g = df_wide_gender_w.filter(pl.col("gender") == g)

    prop_g = df_g.select(
        [
            ((pl.col(c).gt(0) * pl.col("weight")).sum() / pl.col("weight").sum() * 100)
            .round(2)
            .alias(c)
            for c in df_wide.columns
            if c != "pid"
        ]
    ).with_columns(pl.lit(g).alias("gender"))

    results.append(prop_g)


[table.unpivot() for table in results]
