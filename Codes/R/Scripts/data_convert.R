# Set-up
if (!require("pacman")) {
    install.packages("pacman")
}
p_load(
    'nanoparquet',
    'haven',
    'dplyr',
    'tidypolars',
    'modelsummary',
    'gtsummary',
    "labelled",
    "gt"
)

# setting
options(scipen = 999) # turn off scientific notation

data_tus <- read_parquet("india_timeuse_full.parquet")

# write_dta(data_tus, "india_tus_per.data", version = 14)
data_tus <- data_tus %>%
    mutate(
        across(
            .cols = c("act_group", "gender", "marital_status"),
            as.factor
        ),
        pid = as.numeric(pid)
    )

data_tus <- data_tus |>
    group_by(pid) |>
    mutate(uid = row_number()) |>
    ungroup()

data_tus <- data_tus |>
    filter(uid == 1)
datasummary(
    act_group ~ (time_poor_TA_abs * gender * marital_status) *
        (Heading("") * weighted.mean * Arguments(na.rm = TRUE, w = weight)),
    data = data_tus,
    fmt = 2
)


gt_data_tus <- datasummary(
    (Heading("Broad Activity Group") * act_group) ~ (time_poor_TA_abs *
        (Heading("Gender") *
            gender) *
        Heading("Marital Status") *
        marital_status) *
        (Heading("") * weighted.mean * Arguments(na.rm = TRUE, w = weight)),
    data = data_tus,
    title = "Time Poverty by Activity, Gender, Marital Status (Kerala)",
    notes = "Weighted means using household weights. Source: TUS 2024.",
    fmt = 2,
    output = "tinytable"
)

gt_data_tus |>
    gt::rm_spanners() |>
    tab_stubhead(label = "Broad Activity Group") |>
    tab_spanner(columns = c(2:5), label = "Male") |>
    tab_spanner(columns = c(6:9), label = "Female") |>
    tab_spanner(columns = c(10:13), label = "Transgender") |>
    cols_label(
        contains("1") ~ "Never Married",
        contains("2") ~ "Currently Married",
        contains("3") ~ "Widowed",
        contains("4") ~ "Divorced/Separated"
    )


tab2 <- data_tus |>
    filter(state_code == 32) |>
    group_by(act_group, gender, marital_status) |>
    summarise(
        mean_tp = weighted.mean(time_poor_TA_abs, weight, na.rm = TRUE),
        .groups = "drop"
    ) |>
    # make factors for nicer ordering/labels if needed
    mutate(
        gender = factor(
            gender,
            levels = c(1, 2, 3),
            labels = c("Male", "Female", "Transgender")
        ),
        marital_status = factor(
            marital_status,
            levels = c(1, 2, 3, 4),
            labels = c(
                "Never Married",
                "Currently Married",
                "Widowed",
                "Divorced/Separated"
            )
        )
    ) |>
    tidyr::pivot_wider(
        id_cols = act_group,
        names_from = c(gender, marital_status),
        values_from = mean_tp
    ) |>
    arrange(act_group) |>
    mutate(across(-1, round, 2)) |>
    slice(-10) |>
    mutate(
        act_group = dplyr::recode(
            act_group,
            `1` = "Employment and related activities",
            `2` = "Production of goods for own use",
            `3` = "Unpaid domestic services",
            `4` = "Unpaid caregiving services",
            `5` = "Unpaid volunteer/trainee work",
            `6` = "Learning",
            `7` = "Social/community/religion",
            `8` = "Culture, leisure, mass media, sports",
            `9` = "Self-care and maintenance"
        )
    )


gt_data_tus2 <- tab2 |>
    gt() |>
    # rename first column header
    cols_label(
        act_group = "Broad Activity Group"
    ) |>
    # Gender spanners: 4 marital-status columns each
    tab_spanner(label = "Male", columns = 2:5) |>
    tab_spanner(label = "Female", columns = 6:9) |>
    # tab_spanner(label = "Transgender", columns = 10:12) |>
    # Marital-status labels on the second header row (column labels)
    cols_label(
        contains("Never Married") ~ "Never Married",
        contains("Currently Married") ~ "Currently Married",
        contains("Widowed") ~ "Widowed",
        contains("Divorced/Separated") ~ "Divorced/Separated"
    )

gtsave(gt_data_tus2, "table_doc.docx")

datasummary(
    Heading("") * time_poor_TA_abs ~ gender *
        marital_status *
        (Heading("") * weighted.mean * Arguments(na.rm = TRUE, w = weight)),
    data = data_tus
)

datasummary(
    Heading("") * time_poor_TA_abs ~
        ((gender + 1) * (marital_status + 1) + 1) *
        (Heading("") * N + Percent()),
    data = data_tus
)


m <- glm(
    time_poor_TA_abs ~ marital_status *
        gender +
        highest_education +
        factor(sector),
    data = data_tus,
    family = binomial()
)
modelsummary(m, fmt = 2, stars = TRUE, exponentiate = TRUE)


m_fe <- feglm(
    time_poor_TA_abs ~ marital_status *
        gender +
        highest_education +
        factor(sector),
    family = "binomial",
    data = data_tus,
    fe = ~state # state fixed effects
)
modelsummary(list(m, m_fe), fmt = 2, stars = TRUE, exponentiate = TRUE)
avg_slopes(m, by = T)
