# ==============================================================================
# Time Use Survey Data Loading and Processing
# ==============================================================================
#
# Author:   Nithin
# Source:   India Time Use Survey 2024 (TUS-2024)
#           https://mospi.gov.in/time-use-survey
#
# Purpose:
#   Loads and processes time-use survey microdata to compute participation rates,
#   average time spent per activity by gender, and prepares aggregated statistics
#   for downstream analysis and visualization.
#
# Inputs:
#   - tus106PER.dta (Stata format, person-level time diary data)
#
# Outputs (saved to data/processed/):
#   - participation_rate.rds     -- Participation rates by gender and activity
#   - avg_time_participant.rds   -- Average minutes per participant by activity
#   - avg_time_person.rds        -- Average minutes per person by activity
#   - final_df.rds               -- Processed person-activity panel
#
# Runtime: ~X min
# ==============================================================================

# 0. SETUP ====================================================================
# source Functions
source("src/r/functions/functions.R")
# Packages
if (!requireNamespace("pacman", quietly = TRUE)) {
  install.packages("pacman")
}
pacman::p_load(
  haven,
  dplyr,
  tidyr,
  lubridate,
  janitor,
  stringr,
  readr,
  here
)
# File Paths
raw <- here("data", "raw")
inter <- here("data", "intermediate")
clean <- here("data", "clean")

# 1. DATA LOADING =============================================================

personal_data <- read_dta(here(raw, "tus106PER.dta")) |>
  clean_names() # using clean names function for consistent naming

# 2. DATA PROCESSING ==========================================================
# Constants
MINUTES_PER_DAY <- 1440
ROUND_DIGITS_MINUTES <- 0

## 2.1 Household and Person IDs
personal_data <- personal_data |>
  add_ids(
    hhid_cols = c("fsu_serial_no", "sample_hh_no"),
    pid_cols = c("fsu_serial_no", "sample_hh_no", "person_serial_no")
  )

## 2.2 Time Adjustments
personal_data <- personal_data |>
  adjust_times(
    start_col = "time_from",
    end_col = "time_to",
    minutes_per_day = MINUTES_PER_DAY
  ) # adjust for next day and also calculate duration

## 2.3 Handle Overlapping Time Slots
slot_counts <- personal_data |>
  summarise(n_rows = n(), .by = c(pid, time_from_m)) |>
  arrange(pid, time_from_m) |>
  filter(n_rows > 1) # count the number of slots per person

df_with_overlaps <- personal_data |>
  left_join(slot_counts, by = c("pid", "time_from_m")) |>
  arrange(pid, time_from_m) |>
  replace_na(list(n_rows = 1))

df_time <- df_with_overlaps |>
  select(c(
    "pid",
    "time_from_m",
    "duration",
    "n_rows",
    "multiple_activity_flag",
    "simultaneous_activity_flag",
    "activity_serial_no"
  )) |>
  arrange(pid, time_from_m) |>
  mutate(n_simul = if_else(is.na(simultaneous_activity_flag), 1, n_rows)) |>
  mutate(duration_adjusted = duration / n_simul) |>
  select(pid, duration_adjusted, time_from_m, activity_serial_no)

## 2.4 Final Data Assembly
final_df <- left_join(
  personal_data,
  df_time,
  by = c("pid", "time_from_m", "activity_serial_no")
) |>
  mutate(
    act_group = parse_number(str_sub(activity_code_3digit, 1, 1)),
    weight = mult / 100
  ) |>
  mutate(across(
    where(is.character),
    ~ na_if(trimws(.x), "")
  ))

# 3. AGGREGATION ==============================================================
# Wide Data
person_wide_gender <- build_person_wide(
  final_df,
  id_vars = c(pid, gender),
  group_var = act_group,
  value_var = duration_adjusted,
  weight_var = weight,
  wide_from = act_group,
  wide_value = person_time
)

# Labels for activities and gender
act_group_lbls <- c(
  "1" ~ "Employment and related activities",
  "2" ~ "Production of goods for own use",
  "3" ~ "Unpaid domestic services",
  "4" ~ "Unpaid caregiving services",
  "5" ~ "Unpaid volunteer/trainee work",
  "6" ~ "Learning",
  "7" ~ "Social/community/religion",
  "8" ~ "Culture, leisure, mass media, sports",
  "9" ~ "Self-care and maintenance"
)

gender_lbls <- c(
  "1" ~ "Male",
  "2" ~ "Female",
  "3" ~ "Transgender"
)

# Calculate statistics
participation_rate <- compute_tus_stat(
  person_wide_gender,
  act_group_lbls,
  gender_lbls,
  stat = "participation_rate"
)


avg_time_participant <- compute_tus_stat(
  person_wide_gender,
  act_group_lbls,
  gender_lbls,
  stat = "avg_time_participant",
  round_digits_minutes = ROUND_DIGITS_MINUTES
)


avg_time_person <- compute_tus_stat(
  person_wide_gender,
  act_group_lbls,
  gender_lbls,
  stat = "avg_time_person",
  round_digits_minutes = ROUND_DIGITS_MINUTES
)
