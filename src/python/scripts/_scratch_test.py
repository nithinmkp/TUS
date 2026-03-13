india_df = build_timeuse_by_state("data/raw/personal.csv")
india_gender_marital_df = pivot_timeuse(
    india_df, group_cols=["gender", "marital_status"]
)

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

india_gender_marital_tus = tus_cal(
    india_gender_marital_df,
    group_cols=["gender", "marital_status"],
    value_col_label=actgrp_lbl,
    measure="participation",
)

from great_tables import GT

GT(india_gender_marital_tus)

india_df.group_by(["pid", "act_group"])

wide = (
    india_df.collect()
    .drop_nulls(subset=["act_group"])
    .pivot(
        index="pid",
        on="act_group",
        values="duration_adjusted",
        aggregate_function="sum",
    )
    .fill_null(0)
    .rename({str(i): f"act{i}" for i in range(1, 10)})
    # 3) add total across all act1..act9 to verify
    .with_columns(
        pl.sum_horizontal([f"act{i}" for i in range(1, 10)]).alias("total_minutes")
    )
)

india_df.collect().drop_nulls(subset=["act_group"]).pivot(
    index="pid", on="act_group", values="duration_adjusted", aggregate_function="sum"
)


wide = (
    india_df.drop_nulls(subset=["act_group"])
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


wide.join(
    india_df.select(["pid", "age"]).unique(),
    on="pid",
    how="left",
).with_columns(
    [
        pl.col("act9").alias("TN"),
        pl.when((pl.col("age") >= 6) & (pl.col("age") <= 14))
        .then(pl.col("act6"))
        .otherwise(0)
        .alias("T_learn_committed"),
        pl.when((pl.col("age") >= 6) & (pl.col("age") <= 14))
        .then(0)
        .otherwise(pl.col("act6"))
        .alias("T_learn_discr"),
    ]
).with_columns(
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
).with_columns(
    [
        # TA: allocatable time = 1440 - TN - TC  (Vickery/Harvey–Mukhopadhyay style) [web:164][web:254]
        (1440 - pl.col("TN") - pl.col("TC")).alias("TA"),
    ]
).collect()

time_poverty_df = compute_time_poverty(tus_df=india_df)

full_df = india_df.collect().join(time_poverty_df, on=["pid", "age"], how="left")
full_df.columns

full_df.select(
    ["hhid", "pid"] + [c for c in full_df.columns if c not in ["pid", "hhid"]]
)

full_df.write_parquet("india_timeuse_full.parquet")
