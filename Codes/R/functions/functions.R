# Functions
add_ids <- function(
  df,
  hhid_cols,
  pid_cols = NULL,
  hhid_name = "hhid",
  pid_name = "pid"
) {
  hhid_sym <- rlang::sym(hhid_name)
  pid_sym <- rlang::sym(pid_name)

  df <- df |>
    dplyr::mutate(
      {{ hhid_sym }} := dplyr::across(dplyr::all_of(hhid_cols)) |>
        purrr::pmap_chr(paste0)
    )

  if (!is.null(pid_cols)) {
    df <- df |>
      dplyr::mutate(
        {{ pid_sym }} := dplyr::across(dplyr::all_of(pid_cols)) |>
          purrr::pmap_chr(paste0)
      ) |>
      dplyr::relocate(dplyr::all_of(c(hhid_name, pid_name))) |>
      dplyr::mutate(dplyr::across(
        dplyr::all_of(c(hhid_name, pid_name)),
        as.numeric
      ))
  } else {
    df <- df |>
      dplyr::relocate(dplyr::all_of(hhid_name)) |>
      dplyr::mutate(dplyr::across(
        dplyr::all_of(hhid_name),
        as.numeric
      ))
  }

  dplyr::arrange(df, dplyr::across(dplyr::all_of(hhid_name)))
}


adjust_times <- function(
  df,
  start_col = "time_from",
  end_col = "time_to",
  suffix = "_m",
  minutes_per_day = 1440L
) {
  start_sym <- rlang::sym(start_col)
  end_sym <- rlang::sym(end_col)

  start_m <- paste0(start_col, suffix)
  end_m <- paste0(end_col, suffix)

  df |>
    dplyr::mutate(dplyr::across(
      dplyr::all_of(c(start_col, end_col)),
      \(x) {
        lubridate::hour(lubridate::hm(x)) *
          60 +
          lubridate::minute(lubridate::hm(x))
      },
      .names = "{.col}_m"
    )) |>
    dplyr::mutate(
      !!end_m := dplyr::if_else(
        .data[[end_m]] < .data[[start_m]],
        .data[[end_m]] + minutes_per_day,
        .data[[end_m]]
      ),
      duration = .data[[end_m]] - .data[[start_m]]
    )
}


build_person_wide <- function(
  df,
  id_vars = c(pid, gender),
  group_var = act_group,
  value_var = duration_adjusted,
  weight_var = weight,
  wide_from = act_group,
  wide_value = person_time
) {
  df |>
    dplyr::summarise(
      {{ wide_value }} := sum({{ value_var }}, na.rm = TRUE),
      {{ weight_var }} := dplyr::first({{ weight_var }}),
      .by = c({{ id_vars }}, {{ group_var }})
    ) |>
    filter(!is.na({{ group_var }})) |>
    dplyr::arrange({{ group_var }}) |>
    tidyr::pivot_wider(
      names_from = {{ wide_from }},
      values_from = {{ wide_value }}
    )
}

compute_tus_stat <- function(
  person_wide_gender_df,
  act_group_lbls,
  gender_lbls,
  stat = c("participation_rate", "avg_time_person", "avg_time_participant"),
  round_digits_minutes = 0
) {
  stat <- match.arg(stat)

  out <- person_wide_gender_df |>
    dplyr::summarise(
      dplyr::across(
        where(is.numeric) & !dplyr::all_of(c("pid", "weight")),
        ~ {
          x <- .x
          w <- .data[["weight"]]

          if (stat == "participation_rate") {
            val <- sum((x > 0) * w, na.rm = TRUE) / sum(w, na.rm = TRUE) * 100
          } else if (stat == "avg_time_person") {
            val <- sum(x * w, na.rm = TRUE) / sum(w, na.rm = TRUE)
            val <- round(val, digits = round_digits_minutes)
          } else {
            # avg_time_participant
            num <- sum(x[x > 0] * w[x > 0], na.rm = TRUE)
            den <- sum(w[x > 0], na.rm = TRUE)
            val <- ifelse(den == 0, NA_real_, num / den)
            val <- round(val, digits = round_digits_minutes)
          }

          val
        }
      ),
      .by = gender
    )

  out |>
    tidyr::pivot_longer(-gender) |>
    dplyr::arrange(as.numeric(name)) |>
    dplyr::mutate(
      name = dplyr::case_match(name, !!!act_group_lbls, .default = name),
      gender = dplyr::case_match(gender, !!!gender_lbls, .default = gender)
    ) |>
    tidyr::pivot_wider(
      names_from = gender,
      values_from = value
    )
}
