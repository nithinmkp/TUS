#############################################################################
# 03-Regressions.R
# Regression-based indices with interest rate
# 2-panel plot, shaded regime (2016–2025), event annotations
#############################################################################

# -------------------------------
# Set up
# -------------------------------

if (!require("pacman")) {
  install.packages("pacman")
}

pacman::p_load(
  dplyr,
  tidyr,
  readxl,
  janitor,
  lubridate,
  ggplot2,
  ggthemes
)

# -------------------------------
# Sample period
# -------------------------------

sample_start_date <- as.Date("2014-04-01")
sample_end_date   <- as.Date("2025-12-01")

# -------------------------------
# REGRESSION-BASED INDICES
# -------------------------------

mod1 <- lm(gr_iip ~ wacr_z + reer_z + wpi_z + m3_z, data = data_z)
coefs1 <- coef(mod1)[-1]

mod2 <- lm(
  gr_iip ~ wacr_z + reer_z + wpi_z + m3_z + nbf_credit_z + spread_z,
  data = data_z
)
coefs2 <- coef(mod2)[-1]

data_z <- data_z |>
  mutate(
    ind  = wacr_z * coefs1[1] +
      reer_z * coefs1[2] +
      wpi_z  * coefs1[3] +
      m3_z   * coefs1[4],
    
    ind2 = wacr_z * coefs2[1] +
      reer_z * coefs2[2] +
      wpi_z  * coefs2[3] +
      m3_z   * coefs2[4] +
      nbf_credit_z * coefs2[5] +
      spread_z     * coefs2[6]
  )

# -------------------------------
# Interest rate data
# -------------------------------

data1 <- read_excel("wacr_data.xlsx") |>
  clean_names() |>
  mutate(month_excel = as.Date(month_excel)) |>
  filter(month_excel >= sample_start_date,
         month_excel <= sample_end_date)

# -------------------------------
# Merge for plotting
# -------------------------------

plot_data <- data_z |>
  mutate(month_excel = as.Date(month_excel)) |>
  filter(month_excel >= sample_start_date,
         month_excel <= sample_end_date) |>
  select(month_excel, ind, ind2) |>
  left_join(
    data1 |> select(month_excel, average),
    by = "month_excel"
  )

# -------------------------------
# Long format + panels
# -------------------------------

panel_data <- plot_data |>
  pivot_longer(
    cols = c(average, ind, ind2),
    names_to = "series",
    values_to = "value"
  ) |>
  mutate(
    series = case_when(
      series == "average" ~ "Interest Rate",
      series == "ind"     ~ "Index 1",
      series == "ind2"    ~ "Index 2"
    ),
    panel = ifelse(series == "Interest Rate",
                   "Interest Rate",
                   "Financial Condition Indices")
  )

# -------------------------------
# Direct label positions
# -------------------------------

label_data <- panel_data |>
  group_by(series, panel) |>
  filter(month_excel == max(month_excel)) |>
  ungroup()

# -------------------------------
# Regime + Event Dates
# -------------------------------

regime_start <- as.Date("2016-01-01")
regime_end   <- as.Date("2025-12-01")

infl_targeting <- as.Date("2016-08-01")
demonetisation <- as.Date("2016-11-08")
gdp_rebase     <- as.Date("2017-01-01")
covid_start    <- as.Date("2020-03-01")

# -------------------------------
# FINAL PLOT
# -------------------------------

ggplot(panel_data, aes(x = month_excel, y = value, color = series)) +
  
  # REGIME SHADE (2016–2025)
  geom_rect(
    aes(xmin = regime_start, xmax = regime_end,
        ymin = -Inf, ymax = Inf),
    fill = "grey80",
    alpha = 0.25,
    inherit.aes = FALSE
  ) +
  
  # Lines
  geom_line(linewidth = 1) +
  
  # Panels
  facet_wrap(~ panel, scales = "free_y", ncol = 1) +
  
  # EVENT MARKERS
  geom_vline(xintercept = infl_targeting,
             linetype = "dashed", color = "blue", linewidth = 0.7) +
  
  geom_vline(xintercept = demonetisation,
             linetype = "dashed", color = "darkgreen", linewidth = 0.7) +
  
  geom_vline(xintercept = gdp_rebase,
             linetype = "dashed", color = "purple", linewidth = 0.7) +
  
  geom_vline(xintercept = covid_start,
             linetype = "dashed", color = "red", linewidth = 0.9) +
  
  # EVENT LABELS
  annotate("text", x = infl_targeting, y = Inf,
           label = "Inflation Targeting",
           angle = 90, vjust = -0.5, size = 3.3, color = "blue") +
  
  annotate("text", x = demonetisation, y = Inf,
           label = "Demonetisation",
           angle = 90, vjust = -0.5, size = 3.3, color = "darkgreen") +
  
  annotate("text", x = gdp_rebase, y = Inf,
           label = "GDP Base Revision (2017)",
           angle = 90, vjust = -0.5, size = 3.3, color = "purple") +
  
  annotate("text", x = covid_start, y = Inf,
           label = "COVID-19",
           angle = 90, vjust = -0.5, size = 3.5, color = "red") +
  
  # DIRECT LINE LABELS
  geom_text(
    data = label_data,
    aes(label = series),
    hjust = -0.1,
    size = 4,
    show.legend = FALSE
  ) +
  
  # MONTHLY AXIS
  scale_x_date(
    date_breaks = "6 months",
    date_labels = "%b-%Y",
    expand = expansion(mult = c(0.01, 0.15))
  ) +
  
  labs(
    title = "Interest Rate and Financial Condition Indices\n(Shaded Regime: 2016–2025)",
    x = "Month",
    y = "Value"
  ) +
  
  theme_clean() +
  theme(
    legend.position = "none",
    axis.text.x = element_text(angle = 45, hjust = 1)
  )
