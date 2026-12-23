from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Annotated


# 2026 Federal Tax Parameters (Single Filer, IRS Rev. Proc. 2025-32 & OBBBA)
STANDARD_DEDUCTION_2026_SINGLE = 16_100.0
ADDITIONAL_STANDARD_DEDUCTION_65_PLUS_2026_SINGLE = 2_050.0

ORDINARY_BRACKETS_2026_SINGLE: tuple[tuple[float, float], ...] = (
  (12_400.0, 0.10),
  (50_400.0, 0.12),
  (105_700.0, 0.22),
  (201_775.0, 0.24),
  (256_225.0, 0.32),
  (640_600.0, 0.35),
  (float("inf"), 0.37),
)

LTCG_0_MAX_2026_SINGLE = 49_450.0
LTCG_15_MAX_2026_SINGLE = 545_500.0

SS_TIER1_THRESHOLD_SINGLE = 25_000.0
SS_TIER2_THRESHOLD_SINGLE = 34_000.0

NIIT_RATE = 0.038
NIIT_THRESHOLD_SINGLE = 200_000.0
ADDITIONAL_MEDICARE_RATE = 0.009
ADDITIONAL_MEDICARE_THRESHOLD_SINGLE = 200_000.0

MAX_ANNUAL_CAPITAL_LOSS_DEDUCTION = 3_000.0
RENTAL_PAL_ALLOWANCE = 25_000.0
RENTAL_PAL_PHASEOUT_START = 100_000.0
RENTAL_PAL_PHASEOUT_RATE = 0.50

# 2026 New York State Tax Parameters (Single Filer, IT-2105-I)
NY_STANDARD_DEDUCTION_2026_SINGLE = 8_000.0
NY_IRA_EXCLUSION_2026 = 20_000.0
NY_RECAPTURE_START_SINGLE = 107_650.0

# Tax brackets for NY State
NY_BRACKETS_2026_SINGLE: tuple[tuple[float, float], ...] = (
  (8_500.0, 0.039),
  (11_700.0, 0.044),
  (13_900.0, 0.0515),
  (80_650.0, 0.054),
  (215_400.0, 0.059),
  (1_077_550.0, 0.0685),
  (5_000_000.0, 0.0965),
  (25_000_000.0, 0.103),
  (float("inf"), 0.109),
)

# 2026 NY Health Insurance & ACA Subsidy Parameters (Single Household of 1)
# NY Medicaid & Essential Plan use 2026 HHS FPL ($15,960); Essential Plan capped at 200% FPL (eff. July 1, 2026)
NY_MEDICAID_MAX_AGI_2026 = 22_025.0  # 138% of $15,960 rounded
NY_ESSENTIAL_PLAN_MAX_AGI_2026 = 31_920.0  # 200% of $15,960

# Federal Poverty Level for ACA:
# 2026 ACA PTC uses 2025 HHS FPL ($15,650) per 26 CFR 1.36B-1(h) & IRS Rev. Proc. 2025-25
ACA_FPL_2026_SINGLE = 15_960.0
# Subsidies abruptly end at this FPL multiple
ACA_MAX_FPL_RATIO_2026 = 4.0  # 400% FPL cliff returned for 2026
# Expected cost of an ACA Bronze plan (unsubsidized)
ACA_BRONZE_MONTHLY_PREMIUM_2026 = 1_000.0
# Benchmark for subsidy = Second-Lowest-Cost Silver Plan (SLCSP) - for Clinton County NY
ACA_SLCSP_MONTHLY_PREMIUM_2026 = 1_300.0

ACA_APPLICABLE_PERCENTAGES_2026: tuple[tuple[float, float, float, float], ...] = (
  (0.0, 1.33, 0.0210, 0.0210),
  (1.33, 1.50, 0.0314, 0.0419),
  (1.50, 2.00, 0.0419, 0.0660),
  (2.00, 2.50, 0.0660, 0.0844),
  (2.50, 3.00, 0.0844, 0.0996),
  (3.00, 4.00, 0.0996, 0.0996),
)


class NYHealthPlan(StrEnum):
  MEDICAID = "NY Medicaid"
  ESSENTIAL_PLAN = "NY Essential Plan"
  ACA_BRONZE = "ACA Bronze"
  MEDICARE = "Medicare A+B+D+G(high-ded)"


@dataclass(frozen=True)
class HealthInsuranceEstimate:
  plan: NYHealthPlan
  annual_premium: float
  monthly_premium: float
  annual_subsidy: float


@dataclass(frozen=True)
class FieldSpec:
  """UI/slider metadata attached via typing.Annotated on AnnualIncome fields."""
  label: str
  min_val: float
  max_val: float
  step: float = 1.0
  default: float = 0.0


@dataclass
class AnnualIncome:
  # Applicable year
  year: Annotated[int, FieldSpec("Tax Year", 2026, 2035, step=1, default=2026)] = 2026
  # Age of the taxpayer at the end of the year
  age: Annotated[int, FieldSpec("Age", 18, 100, step=1, default=40)] = 40
  # Ordinary W2 income
  employment_income: Annotated[float, FieldSpec("Employment Income (W2)", 0.0, 500_000.0, step=1_000.0)] = 0
  # Interest income
  taxable_interest: Annotated[float, FieldSpec("Taxable Interest", 0.0, 100_000.0, step=500.0)] = 0
  # Non-qualified dividend income only (excludes qualified dividends)
  nonqualified_dividends: Annotated[float, FieldSpec("Non-Qualified Dividends", 0.0, 150_000.0, step=500.0)] = 0
  # Qualified dividends (taxed at capital-gains tax rate)
  qualified_dividends: Annotated[float, FieldSpec("Qualified Dividends", 0.0, 150_000.0, step=500.0)] = 0

  # Taxable money taken out of Trad IRA
  traditional_ira_distributions: Annotated[float, FieldSpec("Traditional IRA Distributions", 0.0, 300_000.0, step=1_000.0)] = 0
  # Long-term capital gains. We ignore short-term gains
  capital_gains_lt: Annotated[float, FieldSpec("Long-Term Capital Gains", 0.0, 200_000.0, step=1_000.0)] = 0

  # Actual rental income minus same-year deductions (ongoing costs)
  net_rental_income: Annotated[float, FieldSpec("Net Rental Income", 0.0, 150_000.0, step=500.0)] = 0
  # For rental properly, amount of the depreciation of the building for this year (spread over 27.5 years)
  rental_capital_depreciation: Annotated[float, FieldSpec("Rental Capital Depreciation", 0.0, 100_000.0, step=500.0)] = 0

  # Retirement benefits received
  social_security_benefits: Annotated[float, FieldSpec("Social Security Benefits", 0.0, 80_000.0, step=500.0)] = 0

  def __str__(self) -> str:
    lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self)]
    return "AnnualIncome(" + "; ".join(lines) + ")"

  def calculate_all_taxes(self) -> "AnnualTaxes":
    """Federal + NY Taxes"""
    taxes = self.calculate_federal_tax()
    calculate_new_york_tax(self, taxes)
    return taxes

  def calculate_federal_tax(self) -> "AnnualTaxes":
    """Calculate 2026 federal tax owing (single, no dependents, standard deduction)."""
    return calculate_federal_tax(self)

  def calculate_new_york_tax(self, taxes: "AnnualTaxes | None" = None) -> float:
    """Calculate 2026 New York State tax owing (single, no dependents, standard deduction)."""
    return calculate_new_york_tax(self, taxes)

  def calculate_ny_health_insurance(
    self,
    bronze_monthly_premium: float = ACA_BRONZE_MONTHLY_PREMIUM_2026,
    slcsp_monthly_premium: float = ACA_SLCSP_MONTHLY_PREMIUM_2026,
  ) -> HealthInsuranceEstimate:
    """Compute applicable NY health plan and after-subsidy premium based on ACA MAGI."""
    return calculate_ny_health_insurance(
      self.calculate_federal_tax().aca_magi,
      self.age,
      bronze_monthly_premium=bronze_monthly_premium,
      slcsp_monthly_premium=slcsp_monthly_premium,
    )


@dataclass
class AnnualTaxes:
  # Adjusted gross income
  agi: float
  # Modified AGI for purposes of ACA Subsidies (adds non-taxable SS, tax-exempt interest, foreign income)
  aca_magi: float
  # Federal taxable income (after deductions)
  federal_taxable_income: float
  # Total federal taxes to pay
  federal_taxes: float
  # New York state tax
  new_york_taxes: float = 0.0

  def __str__(self) -> str:
    lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self)]
    return "AnnualTaxes(" + "; ".join(lines) + ")"


def _taxable_social_security(non_ss_agi: float, ss_benefits: float) -> float:
  """Compute taxable portion of Social Security benefits per IRS Form 1040 worksheet (Single)."""
  if ss_benefits <= 0.0:
    return 0.0

  provisional_income = non_ss_agi + 0.5 * ss_benefits
  if provisional_income <= SS_TIER1_THRESHOLD_SINGLE:
    return 0.0

  if provisional_income <= SS_TIER2_THRESHOLD_SINGLE:
    return min(
      0.5 * ss_benefits,
      0.5 * (provisional_income - SS_TIER1_THRESHOLD_SINGLE),
    )

  tier1 = min(
    0.5 * ss_benefits,
    0.5 * (SS_TIER2_THRESHOLD_SINGLE - SS_TIER1_THRESHOLD_SINGLE),
  )
  tier2 = 0.85 * (provisional_income - SS_TIER2_THRESHOLD_SINGLE)
  return min(0.85 * ss_benefits, tier1 + tier2)


def _progressive_tax(
  income: float,
  brackets: tuple[tuple[float, float], ...],
) -> float:
  """Apply progressive tax brackets to a non-negative taxable income."""
  if income <= 0.0:
    return 0.0

  tax = 0.0
  prev_limit = 0.0
  for upper_limit, rate in brackets:
    if income <= prev_limit:
      break
    taxable_in_bracket = min(income, upper_limit) - prev_limit
    tax += taxable_in_bracket * rate
    prev_limit = upper_limit
  return tax


def _preferential_gains_tax(
  ordinary_taxable_income: float,
  preferential_income: float,
) -> float:
  """Tax qualified dividends and net LTCG stacked above ordinary taxable income."""
  if preferential_income <= 0.0:
    return 0.0

  zero_room = max(0.0, LTCG_0_MAX_2026_SINGLE - ordinary_taxable_income)
  taxed_at_0 = min(preferential_income, zero_room)

  remaining = preferential_income - taxed_at_0
  fifteen_start = max(ordinary_taxable_income, LTCG_0_MAX_2026_SINGLE)
  fifteen_room = max(0.0, LTCG_15_MAX_2026_SINGLE - fifteen_start)
  taxed_at_15 = min(remaining, fifteen_room)

  taxed_at_20 = remaining - taxed_at_15
  return 0.15 * taxed_at_15 + 0.20 * taxed_at_20


def _compute_non_ss_agi(income: AnnualIncome) -> tuple[float, float, float, float]:
  """Compute non-Social-Security AGI and investment components."""
  qualified_divs = max(0.0, income.qualified_dividends)
  total_dividends = income.nonqualified_dividends + income.qualified_dividends

  # Capital gains/losses: up to $3,000 net capital loss deductible against ordinary income.
  if income.capital_gains_lt >= 0.0:
    capital_gain_for_agi = income.capital_gains_lt
    net_ltcg = income.capital_gains_lt
  else:
    capital_gain_for_agi = max(-MAX_ANNUAL_CAPITAL_LOSS_DEDUCTION, income.capital_gains_lt)
    net_ltcg = 0.0

  # Rental income after depreciation, applying IRC Sec. 469(i) $25k passive loss allowance.
  raw_rental = income.net_rental_income - income.rental_capital_depreciation
  if raw_rental >= 0.0:
    taxable_rental = raw_rental
  else:
    # PAL = Passive Activity Loss
    magi_for_pal = (
      income.employment_income
      + income.taxable_interest
      + total_dividends
      + income.traditional_ira_distributions
      + capital_gain_for_agi
    )
    pal_allowance = max(
      0.0,
      RENTAL_PAL_ALLOWANCE
      - RENTAL_PAL_PHASEOUT_RATE * max(0.0, magi_for_pal - RENTAL_PAL_PHASEOUT_START),
    )
    taxable_rental = -min(-raw_rental, pal_allowance)

  non_ss_agi = (
    income.employment_income
    + income.taxable_interest
    + total_dividends
    + income.traditional_ira_distributions
    + capital_gain_for_agi
    + taxable_rental
  )
  return non_ss_agi, qualified_divs, net_ltcg, taxable_rental


def calculate_federal_tax(income: AnnualIncome) -> AnnualTaxes:
  """Calculate 2026 federal tax owing for a single filer with no dependents.

  Assumptions:
  - Single filing status, no dependents, not blind.
  - Standard deduction (plus age 65+ additional standard deduction).
  - 2026 IRS tax year rates (Rev. Proc. 2025-32).
  - Ignores Alternative Minimum Tax (AMT) and tax credits (e.g., EIC).
  - Includes Net Investment Income Tax (3.8%) and Additional Medicare Tax (0.9%).
  """
  non_ss_agi, qualified_divs, net_ltcg, taxable_rental = _compute_non_ss_agi(income)
  taxable_ss = _taxable_social_security(non_ss_agi, income.social_security_benefits)
  #print(f"Taxable SS: ${taxable_ss}")
  agi = non_ss_agi + taxable_ss
  non_taxable_ss = max(0.0, income.social_security_benefits) - taxable_ss
  magi_for_aca = agi + non_taxable_ss

  # 2026 standard deduction + age 65+ additional standard deduction.
  deduction = STANDARD_DEDUCTION_2026_SINGLE
  if income.age >= 65:
    deduction += ADDITIONAL_STANDARD_DEDUCTION_65_PLUS_2026_SINGLE

  federal_taxable_income = max(0.0, agi - deduction)

  # Qualified Dividends and Capital Gain Tax Worksheet stacking.
  preferential_income = qualified_divs + net_ltcg
  ordinary_taxable_income = max(0.0, federal_taxable_income - preferential_income)
  taxed_preferential = federal_taxable_income - ordinary_taxable_income

  ordinary_tax = _progressive_tax(ordinary_taxable_income, ORDINARY_BRACKETS_2026_SINGLE)
  ltcg_tax = _preferential_gains_tax(ordinary_taxable_income, taxed_preferential)

  # Net Investment Income Tax (Form 8960) & Additional Medicare Tax (Form 8959).
  net_investment_income = max(
    0.0,
    income.taxable_interest
    + income.nonqualified_dividends
    + income.qualified_dividends
    + net_ltcg
    + taxable_rental,
  )
  niit = NIIT_RATE * min(net_investment_income, max(0.0, agi - NIIT_THRESHOLD_SINGLE))
  additional_medicare = ADDITIONAL_MEDICARE_RATE * max(
    0.0,
    income.employment_income - ADDITIONAL_MEDICARE_THRESHOLD_SINGLE,
  )

  # Penalty for early Traditional IRA distributions
  ira_penalty = 0
  if (income.age < 60):
    ira_penalty += income.traditional_ira_distributions * 0.1

  federal_taxes = round(ordinary_tax + ltcg_tax + niit + additional_medicare + ira_penalty, 2)
  return AnnualTaxes(
    agi=round(agi, 2),
    aca_magi=round(magi_for_aca, 2),
    federal_taxable_income=round(federal_taxable_income, 2),
    federal_taxes=federal_taxes,
  )


def calculate_new_york_tax(
  income: AnnualIncome,
  taxes: AnnualTaxes | None = None,
) -> float:
  """Calculate 2026 New York State income tax owing (single, full-year NYS resident).

  Assumptions:
  - Single filing status, no dependents, standard deduction ($8,000).
  - Full-year NYS resident outside NYC and Yonkers (no local city taxes).
  - 2026 NYS tax rates and tax benefit recapture worksheets (Form IT-2105-I).
  - Social Security benefits are 100% exempt.
  - Up to $20,000 Traditional IRA exclusion for taxpayers age 60+ at year-end
    (ensuring age 59.5+ for the full tax year).
  - If an AnnualTaxes object is provided, updates its new_york_taxes field.
  """
  non_ss_agi, _qualified_divs, _net_ltcg, _taxable_rental = _compute_non_ss_agi(income)

  # $20,000 of IRA / pension distributions are excluded at age 60+
  ira_exclusion = (
    min(NY_IRA_EXCLUSION_2026, max(0.0, income.traditional_ira_distributions))
    if income.age >= 60
    else 0.0
  )
  ny_agi = max(0.0, non_ss_agi - ira_exclusion)
  ny_taxable_income = max(0.0, ny_agi - NY_STANDARD_DEDUCTION_2026_SINGLE)

  if ny_taxable_income <= 0.0:
    ny_tax = 0.0
  elif ny_agi <= NY_RECAPTURE_START_SINGLE:
    ny_tax = _progressive_tax(ny_taxable_income, NY_BRACKETS_2026_SINGLE)
  elif ny_agi > 25_000_000.0:
    ny_tax = 0.109 * ny_taxable_income
  elif ny_taxable_income <= 215_400.0:
    # Worksheet 7 (2026 IT-2105-I): phase from schedule tax to flat 5.90%
    flat_tax = 0.059 * ny_taxable_income
    if ny_agi >= 157_650.0:
      ny_tax = flat_tax
    else:
      sched_tax = _progressive_tax(ny_taxable_income, NY_BRACKETS_2026_SINGLE)
      frac = round((ny_agi - NY_RECAPTURE_START_SINGLE) / 50_000.0, 4)
      ny_tax = sched_tax + (flat_tax - sched_tax) * frac
  elif ny_taxable_income <= 1_077_550.0:
    # Worksheet 8 (2026 IT-2105-I)
    sched_tax = _progressive_tax(ny_taxable_income, NY_BRACKETS_2026_SINGLE)
    frac = min(1.0, max(0.0, round((ny_agi - 215_400.0) / 50_000.0, 4)))
    ny_tax = sched_tax + 567.0 + 2_047.0 * frac
  elif ny_taxable_income <= 5_000_000.0:
    # Worksheet 9 (2026 IT-2105-I)
    sched_tax = _progressive_tax(ny_taxable_income, NY_BRACKETS_2026_SINGLE)
    frac = min(1.0, max(0.0, round((ny_agi - 1_077_550.0) / 50_000.0, 4)))
    ny_tax = sched_tax + 2_614.0 + 30_172.0 * frac
  else:
    # Worksheet 10 (2026 IT-2105-I)
    sched_tax = _progressive_tax(ny_taxable_income, NY_BRACKETS_2026_SINGLE)
    frac = min(1.0, max(0.0, round((ny_agi - 5_000_000.0) / 50_000.0, 4)))
    ny_tax = sched_tax + 32_786.0 + 32_500.0 * frac

  rounded_ny_tax = round(ny_tax, 2)
  if taxes is not None:
    taxes.new_york_taxes = rounded_ny_tax
  return rounded_ny_tax


def _aca_applicable_percentage_2026(fpl_ratio: float) -> float:
  """Return 2026 IRC Sec. 36B applicable percentage per IRS Rev. Proc. 2025-25.
  This is the percentage of your income you are expected to pay (contribution) to health insurance """
  for low, high, start_pct, end_pct in ACA_APPLICABLE_PERCENTAGES_2026:
    if fpl_ratio < high or (high == ACA_MAX_FPL_RATIO_2026 and fpl_ratio <= high):
      if start_pct == end_pct:
        return start_pct
      frac = (fpl_ratio - low) / (high - low)
      return start_pct + (end_pct - start_pct) * frac
  return 1.0

# ------------ Medicare Premium Calcs -------------
# 2027 Monthly Baseline Premium Constants (Single Filer, 40+ Work Quarters, Clinton County NY)
PART_A_MONTHLY = 0.00
PART_B_STANDARD_2027 = 209.40
PART_D_PLAN_2027 = 36.00        # Projected 2027 standalone Part D average
MEDIGAP_HDG_CLINTON_2027 = 75   # Mid-tier Clinton County / Albany region High-Deductible Plan G

# 2027 Single-Filer IRMAA Tiers: (upper_bound_magi, total_part_b_premium, part_d_irmaa_surcharge)
IRMAA_TIERS_SINGLE_2027 = [
  (112_000, 209.40, 0.00),
  (141_000, 293.10, 15.40),
  (177_000, 418.80, 39.70),
  (212_000, 544.40, 64.00),
  (499_999.99, 670.00, 88.30),
  (float("inf"), 711.80, 96.40),
]

def estimate_monthly_medicare_premiums(magi: float) -> dict:
  """
  Estimate 2027 monthly and annual Medicare premiums for a single filer with 40+ work quarters,
  covering Parts A, B, D, and Medigap High-Deductible Plan G.
  Args:
      magi: Modified Adjusted Gross Income from 2 years prior (2025 tax return for 2027).
  Returns:
      Dictionary with monthly component premiums and monthly/annual totals.
  """
  part_b, part_d_irmaa = next(
      (b, d) for limit, b, d in IRMAA_TIERS_SINGLE_2027 if magi <= limit
  )
  part_d = round(PART_D_PLAN_2027 + part_d_irmaa, 2)
  total_monthly = round(PART_A_MONTHLY + part_b + part_d + MEDIGAP_HDG_CLINTON_2027, 2)

  return {
    "part_a": PART_A_MONTHLY,
    "part_b": part_b,
    "part_d": part_d,
    "medigap_hd_plan_g": MEDIGAP_HDG_CLINTON_2027,
    "total_monthly": total_monthly,
    "total_annual": round(total_monthly * 12, 2),
  }
# -------------------------------------------------------------------------


def calculate_ny_health_insurance(
  magi_for_aca: float,
  age: int,
  bronze_monthly_premium: float = ACA_BRONZE_MONTHLY_PREMIUM_2026,
  slcsp_monthly_premium: float = ACA_SLCSP_MONTHLY_PREMIUM_2026,
) -> HealthInsuranceEstimate:
  """Determine 2026 NY health insurance plan and after-subsidy premiums from ACA MAGI.

  Assumptions (single household of 1 in NY, 2026):
  - Medicare (age >= 65): Parts A, B, D, and Medigap High-Deductible Plan G.
  - NY Medicaid: ACA MAGI <= $22,025 (138% of 2026 FPL $15,960), $0 premium.
  - NY Essential Plan: $22,025 < ACA MAGI <= $31,920 (200% of 2026 FPL, eff. July 1, 2026), $0 premium.
  - ACA Bronze: ACA MAGI > $31,920, default unsubsidized Bronze premium $1,000/month ($12,000/yr).
  - ACA Premium Tax Credit (IRC Sec. 36B, Rev. Proc. 2025-25) uses 2025 FPL ($15,650)
    with the 400% FPL ($62,600) subsidy cliff active in 2026.
  """
  aca_magi = max(0.0, magi_for_aca)

  # Force Medicare at 65 - ACA is not allowed anyway
  if age >= 65:
    medicare = estimate_monthly_medicare_premiums(aca_magi)
    medicare_cost = medicare["total_annual"]
    return HealthInsuranceEstimate(
      plan=NYHealthPlan.MEDICARE,
      annual_premium=medicare_cost,
      monthly_premium=medicare_cost / 12,
      annual_subsidy=0.0,
    )

  if aca_magi <= NY_MEDICAID_MAX_AGI_2026:
    # Medicaid has no premiums
    return HealthInsuranceEstimate(
      plan=NYHealthPlan.MEDICAID,
      annual_premium=0.0,
      monthly_premium=0.0,
      annual_subsidy=0.0,
    )

  if aca_magi <= NY_ESSENTIAL_PLAN_MAX_AGI_2026:
    return HealthInsuranceEstimate(
      plan=NYHealthPlan.ESSENTIAL_PLAN,
      annual_premium=0.0,
      monthly_premium=0.0,
      annual_subsidy=0.0,
    )

  bronze_annual = 12.0 * bronze_monthly_premium
  slcsp_annual = 12.0 * slcsp_monthly_premium
  fpl_ratio = aca_magi / ACA_FPL_2026_SINGLE

  if fpl_ratio <= ACA_MAX_FPL_RATIO_2026:
    applicable_pct = _aca_applicable_percentage_2026(fpl_ratio)
    expected_contribution = aca_magi * applicable_pct
    # Subsidy is based on second-lowest-cost Silver Plan benchmark.
    annual_subsidy = max(0.0, slcsp_annual - expected_contribution)
  else:
    annual_subsidy = 0.0

  annual_premium = round(max(0.0, bronze_annual - annual_subsidy), 2)
  monthly_premium = round(annual_premium / 12.0, 2)
  return HealthInsuranceEstimate(
    plan=NYHealthPlan.ACA_BRONZE,
    annual_premium=annual_premium,
    monthly_premium=monthly_premium,
    annual_subsidy=round(annual_subsidy, 2),
  )
