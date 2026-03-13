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

data <- read_parquet("tus_per.parquet")

haven::write_dta(data, "tus_per.dta", version = 14)

data_tus <- read_parquet("india_timeuse_full.parquet")

write_dta(data_tus, "india_tus_per.data", version = 14)
data_tus <- data_tus %>%
    mutate(across(
        .cols = c("act_group", "gender", "marital_status"),
        as.factor
    )) #run compulsorly


datasummary(
    act_group ~ (time_poor_TA_abs * gender * marital_status) *
        (Heading("") * weighted.mean * Arguments(na.rm = TRUE, w = weight)),
    data = data_tus,
    fmt = 2
)

data_tus <- data_tus %>%
    # Variable labels (titles)
    set_variable_labels(
        act_group = "Activity Group",
        gender = "Gender",
        marital_status = "Marital Status",
        time_poor_TA_abs = "Time Poor (TA < 240 min)",
        weight = "Household Weight"
    ) %>%
    # Value labels (categories)
    mutate(
        act_group = labelled(
            act_group,
            labels = c(
                "Employment & related" = 1,
                "Own production goods" = 2,
                "Domestic services" = 3,
                "Caregiving" = 4,
                "Volunteer work" = 5,
                "Learning" = 6,
                "Social/religious" = 7,
                "Leisure/media" = 8,
                "Self-care" = 9
            )
        ),

        gender = labelled(
            gender,
            labels = c("Male" = 1, "Female" = 2, "Transgender" = 3)
        ),

        marital_status = labelled(
            marital_status,
            labels = c(
                "Married" = 1,
                "Unmarried" = 2,
                "Widowed" = 3,
                "Divorced" = 4
            )
        )
    ) %>%
    mutate(across(c("act_group", "gender", "marital_status"), as.factor))

datasummary(
    act_group ~ (time_poor_TA_abs * gender * marital_status) *
        (Heading("") * weighted.mean * Arguments(na.rm = TRUE, w = weight)),
    data = data_tus,
    title = "Time Poverty by Activity, Gender, Marital Status (Kerala)",
    notes = "Weighted means using household weights. Source: TUS 2024.",
    fmt = 2
)
