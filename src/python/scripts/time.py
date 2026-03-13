import polars as pl
import janitor.polars
import polars.selectors as cs
from great_tables import GT

df = pl.scan_csv("data/raw/personal.csv", infer_schema=False).clean_names()


df = (
    df.with_columns(
        hhid=pl.col("fsu_serial_no") + pl.col("sample_hh_no"),
        pid=pl.col("fsu_serial_no")
        + pl.col("sample_hh_no")
        + pl.col("person_serial_no"),
    )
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
    .agg(
        pl.len().alias("n_rows_in_slot")  # episodes starting at this slot
    )
    .sort(["pid", "start_min"])
)


repeated_slots = slot_counts.filter(pl.col("n_rows_in_slot") > 1)


df_with_overlap = (
    df.join(
        repeated_slots,
        on=["pid", "start_min"],
        how="left",
    )
    .with_columns(
        pl.col("n_rows_in_slot")
        .fill_null(1)
        .alias("n_rows_in_slot"),  # nonâ€‘repeated â†’ 1
    )
    .with_columns(
        (pl.col("n_rows_in_slot") > 1).alias("has_overlap")  # True if slot repeated
    )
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
        .then(pl.lit(1))  # value if null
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

person_time_gender_act = (
    (
        final_df.group_by(["pid", "gender", "act_group"]).agg(
            person_time=pl.col("duration_adjusted").sum(),
            weight=pl.col("weight").first(),
        )
    )
    .collect()
    .sort(["pid"])
    .filter(pl.col("act_group").is_not_null())
)

person_wide_gender = person_time_gender_act.pivot(
    index=["pid", "gender", "weight"],
    on="act_group",
    values="person_time",
).fill_null(0)

###########################################################
######### Table 1 #######################


results_part = []

for g in ["1", "2"]:
    df_g = person_wide_gender.filter(pl.col("gender") == g)

    prop_g = df_g.select(
        [
            (
                ((pl.col(c) > 0).cast(pl.Int64) * pl.col("weight")).sum()
                / pl.col("weight").sum()
                * 100
            )
            .round(1)
            .alias(c)
            for c in person_wide_gender.columns
            if c not in ["pid", "gender", "weight"]
        ]
    ).with_columns(pl.lit(g).alias("gender"))

    results_part.append(prop_g)

prop_g_part = person_wide_gender.select(
    [
        (
            ((pl.col(c) > 0).cast(pl.Int64) * pl.col("weight")).sum()
            / pl.col("weight").sum()
            * 100
        )
        .round(1)
        .alias(c)
        for c in person_wide_gender.columns
        if c not in ["pid", "gender", "weight"]
    ]
).with_columns(pl.lit(g).alias("gender"))
results_part.append(prop_g_part)

[table.unpivot() for table in results_part]
########################################################################################

###########################################################################
######## Table 7 ####################
results_per = []

for g in ["1", "2"]:
    df_g = person_wide_gender.filter(pl.col("gender") == g)

    prop_g = df_g.select(
        [
            (
                ((pl.col(c)).cast(pl.Int64) * pl.col("weight")).sum()
                / pl.col("weight").sum()
            )
            .round(0)
            .alias(c)
            for c in person_wide_gender.columns
            if c not in ["pid", "gender", "weight"]
        ]
    ).with_columns(pl.lit(g).alias("gender"))

    results_per.append(prop_g)

prop_g_per = person_wide_gender.select(
    [
        (((pl.col(c)).cast(pl.Int64) * pl.col("weight")).sum() / pl.col("weight").sum())
        .round(0)
        .alias(c)
        for c in person_wide_gender.columns
        if c not in ["pid", "gender", "weight"]
    ]
).with_columns(pl.lit(g).alias("gender"))

results_per.append(prop_g_per)

[table.unpivot() for table in results_per]
#########################################################################################

########################################################################################
######## Table 4 ####################
results_per_part = []

for g in ["1", "2"]:
    df_g = person_wide_gender.filter(pl.col("gender") == g)

    prop_g = df_g.select(
        [
            (
                ((pl.col(c)) * pl.col("weight")).filter(pl.col(c) > 0).sum()
                / pl.col("weight").filter(pl.col(c) > 0).sum()
            )
            .round(0)
            .alias(c)
            for c in person_wide_gender.columns
            if c not in ["pid", "gender", "weight"]
        ]
    ).with_columns(pl.lit(g).alias("gender"))

    results_per_part.append(prop_g)

prop_g_per_part = person_wide_gender.select(
    [
        (
            ((pl.col(c)) * pl.col("weight")).filter(pl.col(c) > 0).sum()
            / pl.col("weight").filter(pl.col(c) > 0).sum()
        )
        .round(0)
        .alias(c)
        for c in person_wide_gender.columns
        if c not in ["pid", "gender", "weight"]
    ]
).with_columns(pl.lit(g).alias("gender"))

results_per_part.append(prop_g_per_part)

pivot_list = [
    table.unpivot()
    .head(-1)
    .with_columns(cs.string().cast(pl.Float32))
    .rename({"variable": "Activity Group"})
    .with_columns(pl.col("Activity Group").cast(pl.String))
    .sort("Activity Group")
    .with_columns(
        pl.col("Activity Group").str.slice(0, 1), pl.col("value").cast(pl.Int32)
    )
    for table in results_per_part
]


result = pivot_list[0]
suffixes = ["_1", "_2"]  # Customize for your three tables
for i, df in enumerate(pivot_list[1:], 1):
    result = result.join(df, on="Activity Group", how="left", suffix=f"_{i}")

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

result = result.rename(
    {
        "value": "Male",  #
        "value_1": "Female",
        "value_2": "Person",
    }
).with_columns(pl.col("Activity Group").replace(actgrp_lbl))
