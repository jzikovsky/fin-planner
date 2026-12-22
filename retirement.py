import copy
import math
import sys
from dataclasses import dataclass, fields
from datetime import date
from typing import Annotated

from assets import Assets
from holdings import BaseHoldings
from taxes import AnnualIncome, AnnualTaxes, FieldSpec, HealthInsuranceEstimate

"""Parameters for computing returns and choosing actions"""
@dataclass
class Parameters:
  # -- Financial Params ---
  # Assumed overall inflation multiplier (reduces yields).
  inflation: Annotated[float, FieldSpec("Inflation Rate", 0.0, 0.10, step=0.005, default=0.02)] = 0.02

  # Assumed savings interest rate, nominal (not inflation-adjusted)
  savings_interest_rate_nominal: Annotated[float, FieldSpec("Savings Interest Rate (Nominal)", 0.0, 0.10, step=0.0025, default=0.035)] = 0.035
  # Estimated dividend yield from brokerage funds
  brokerage_dividend_yield: Annotated[float, FieldSpec("Brokerage Dividend Yield", 0.0, 0.08, step=0.0025, default=0.02)] = 0.02
  # 80% of the brokerage dividends are considered Qualified (taxed like capital gains)
  brokerage_dividend_qualified_portion: Annotated[float, FieldSpec("Qualified Dividend Portion", 0.0, 1.0, step=0.05, default=0.8)] = 0.8
  # Estimated annual asset price increase (not including Dividends) = capital gains. Not inflation adjusted
  brokerage_asset_increase: Annotated[float, FieldSpec("Brokerage Asset Growth", 0.0, 0.15, step=0.005, default=0.05)] = 0.05
  # Overall compounded annual yield % for investments in Trad IRA / 401k. NOT Adjusted for inflation
  ira_annual_yield: Annotated[float, FieldSpec("IRA Annual Yield (Nominal)", 0.0, 0.15, step=0.005, default=0.07)] = 0.07

  # --- Retirement choices ---
  # Estimate from the SSA as to your retirement benefits obtained if taking retirement at 67 (full retirement age). Actual benefits will vary with retirement age
  ss_estimated_fra_benefits: Annotated[float, FieldSpec("SS Monthly FRA Benefit", 0.0, 6_000.0, step=100.0, default=3_000.0)] = 3000.0
  # Age at which to start claiming retirement benefits (will ignore monthly differences for now)
  ss_claiming_age: Annotated[int, FieldSpec("SS Claiming Age", 62, 70, step=1, default=70)] = 70

  # --- Spending Algorithm ---
  # Target amount to be spent annually (after tax) - general spending, not counting medical or taxes
  general_spending_target: Annotated[float, FieldSpec("General Spending Target", 0.0, 150_000.0, step=1_000.0, default=50_000.0)] = 50_000.0
  # - Fixed spending amounts
  # Dollars to take out of ROTH IRA (non-penalty distrib only) and spend
  annual_roth_spent: Annotated[float, FieldSpec("Annual Roth Spent", 0.0, 50_000.0, step=1000.0, default=0.0)] = 0.0
  # Dollars to take out of savings and spend
  annual_savings_spent: Annotated[float, FieldSpec("Annual Savings Spent", 0.0, 50_000.0, step=1000.0, default=0.0)] = 0.0
  # - Fund handling logic-
  # Fraction of savings interest income to be returned to savings. 0 = spend all of it.
  savings_interest_reinvestment: Annotated[float, FieldSpec("Savings Interest Reinvested", 0.0, 1.0, step=0.05, default=1.0)] = 1.0
  # Fraction of dividends auto-reinvested. 0 = spend all of it
  dividend_reinvestment: Annotated[float, FieldSpec("Dividends Reinvested", 0.0, 1.0, step=0.05, default=0.0)] = 0.0
  # Amount below which savings cannot be withdrawn anymore
  savings_minimum_balance: Annotated[float, FieldSpec("Savings Minimum Amount", 0.0, 200_000.0, step=5_000.0, default=50_000.0)] = 50_000

  # - Trad IRA Spend -
  trad_ira_drawdown_age_start: Annotated[int, FieldSpec("Age to start Trad IRA", 50, 80, step=1, default=65)] = 65
  trad_ira_drawdown: Annotated[float, FieldSpec("Trad IRA Drawdown", 0.0, 50_000.0, step=1000.0, default=0.0)] = 0.0

  # - Brokerage Selling Logic -
  # ACA MAGI target that still allows 0-premium ACA bronze plan
  target_aca_magi: Annotated[float, FieldSpec("Target ACA MAGI", 0.0, 150_000.0, step=1_000.0, default=43_000.0)] = 43_000.0


@dataclass
class AnnualCashFlow:
  """ Cash Flow ins and Outs.
      Positive for incoming, negative for outgoing.
      Does not include assets growing in value if not realized
  """
  social_security: float = 0
  savings_interest: float = 0
  savings_principal: float = 0
  roth_withdrawal: float = 0
  dividends: float = 0
  brokerage_principal: float = 0
  trad_ira_withdrawal: float = 0
  trad_ira_rmd: float = 0
  trad_ira_penalty: float = 0
  taxes: float = 0
  # premiums for health insurance (will be negative)
  health_insurance: float = 0
  # General spending, not included in other categories
  general_spending: float = 0

  def total(self) -> float:
    return sum(getattr(self, f.name) for f in fields(self))
  def __str__(self) -> str:
     lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self)]
     return "AnnualCashFlow(" + "; ".join(lines) + ")"


@dataclass
class AnnualData:
  """Summary of all the data for a given year"""
  year: int
  age: int
  income: AnnualIncome
  taxes: AnnualTaxes
  cashflow: AnnualCashFlow
  # Assets at the end of the given year
  assets_eoy: Assets



def estimate_ss_benefit(fra_benefit: float, retirement_age: float, fra: float = 67.0) -> float:
  """
  Estimate monthly U.S. Social Security retirement benefit given an FRA (67) benefit.

  Rules used (born 1960 or later, FRA = 67):
  - Earliest claiming age: 62 (capped at 62 if below? Raises ValueError here).
  - Early retirement reduction: 5/9 of 1% per month for first 36 months before FRA,
    plus 5/12 of 1% per month beyond 36 months.
  - Delayed retirement credits: 2/3 of 1% per month (8%/year) past FRA, capped at age 70.
  """
  if fra_benefit < 0:
    raise ValueError("fra_benefit must be non-negative")
  if retirement_age < 62.0:
    raise ValueError("retirement_age must be at least 62.0")

  effective_age = min(retirement_age, 70.0)
  months_diff = round((effective_age - fra) * 12)

  if months_diff == 0:
    multiplier = 1.0
  elif months_diff < 0:
    early_months = abs(months_diff)
    first_36 = min(early_months, 36)
    extra_months = max(0, early_months - 36)
    reduction = first_36 * (5 / 9 / 100) + extra_months * (5 / 12 / 100)
    multiplier = 1.0 - reduction
  else:
    credit = months_diff * (2 / 3 / 100)
    multiplier = 1.0 + credit

  return round(fra_benefit * multiplier, 2)

def calculate_fra_benefit(
    indexed_earnings: list[float],
    bend_points: tuple[float, float] = (1340.0, 8077.0),
) -> float:
  """
  Calculates your monthly Social Security benefit at Full Retirement Age (PIA).

  Args:
      indexed_earnings: List of annual covered earnings (already wage-indexed and
                        capped at each year's Social Security taxable maximum).
      bend_points: PIA bend points for the year you turn 62 (2027 defaults: $1,340 and $8,077).

  Returns:
      Estimated monthly FRA benefit (rounded down to the nearest dime, per SSA rules).
  """
  # 1. Take the top 35 years (padding with $0 if fewer than 35 years)
  top_35 = sorted(indexed_earnings, reverse=True)[:35]
  top_35.extend([0.0] * (35 - len(top_35)))
  # 2. Calculate Average Indexed Monthly Earnings (AIME), rounded down to whole dollar
  aime = math.floor(sum(top_35) / 420.0)
  # 3. Apply the 90% / 32% / 15% bend-point formula
  bp1, bp2 = bend_points
  if aime <= bp1:
    pia = 0.90 * aime
  elif aime <= bp2:
    pia = (0.90 * bp1) + 0.32 * (aime - bp1)
  else:
    pia = (0.90 * bp1) + (0.32 * (bp2 - bp1)) + 0.15 * (aime - bp2)
  # 4. SSA rounds PIA down to the next lower dime ($0.10)
  return math.floor(pia * 10) / 10.0

  # --- Example Usage ---
  # 30 years of indexed earnings at $80,000/yr (5 zero years automatically padded)
  # earnings = [128750,125777,121956,147829,184400,183248,179357,177353,184019,179258,178839,180206,171620,167750,175057,175730,176100]
  # earnings += [176100]*5
  # print(f"Estimated Monthly FRA Benefit: ${calculate_fra_benefit(earnings):.2f}")


# ====================================================================================
RMD_DIVISORS_75_PLUS = (
  24.6, 23.7, 22.9, 22.0, 21.1, 20.2, 19.4, 18.5, 17.7, 16.8,  # 75–84
  16.0, 15.2, 14.4, 13.7, 12.9, 12.2, 11.5, 10.8, 10.1, 9.5,   # 85–94
  8.9, 8.4, 7.8, 7.3, 6.8, 6.4, 6.0, 5.6, 5.2, 4.9,            # 95–104
  4.6, 4.3, 4.1, 3.9, 3.7, 3.5, 3.4, 3.3, 3.1, 3.0,            # 105–114
  2.9, 2.8, 2.7, 2.5, 2.3, 2.0                                 # 115–120+
)

def trad_ira_calculate_rmd(age: int, prior_year_end_balance: float) -> float:
  """
    Compute Required Minimum Distributions from trad IRA vs age.
    Returns: annual RMD required.
  """
  if age < 75 or prior_year_end_balance <= 0:
    return 0.0
  divisor = RMD_DIVISORS_75_PLUS[min(age - 75, len(RMD_DIVISORS_75_PLUS) - 1)]
  return round(prior_year_end_balance / divisor, 2)



# ====================================================================================
def process_year(year:int, age:int, params:Parameters, assets: Assets):
  """Advance the clock by one year.
   - Withdraw funds as described by parameters.
   - Calculate investment earnings
   Returns: AnnualData
  """
  print(f"===== Starting year {year}, age {age} =====")
  # Actual amount spent on things
  cashflow = AnnualCashFlow()
  # Income earned for tax purposes
  annual_income = AnnualIncome(year, age)
  purchase_date = date(year, 1, 1)

  # --- Social Security Retirement---
  if (age >= params.ss_claiming_age):
    annual_ss = 12 * estimate_ss_benefit(params.ss_estimated_fra_benefits, params.ss_claiming_age)
    cashflow.social_security = annual_ss
    annual_income.social_security_benefits = annual_ss
    print(f"Claiming ${annual_ss:,.0f} Social Security")
  else:
    cashflow.social_security = 0
    annual_income.social_security_benefits = 0

  # --- Taxable Savings Funds ----
  interest_earned = assets.savings_funds * params.savings_interest_rate_nominal
  cashflow.savings_interest = interest_earned
  annual_income.taxable_interest = cashflow.savings_interest
  # Reinvest a portion of the interest
  interest_saved = interest_earned * params.savings_interest_reinvestment
  interest_kept = interest_earned - interest_saved
  assets.savings_funds += interest_saved
  cashflow.savings_principal -= interest_saved
  print(f"Savings Interest: Earned ${interest_earned:,.0f}, Reinvested ${interest_saved:,.0f}, Kept ${interest_kept:,.0f} for other spending")

  # Now spending savings principal
  cashflow.savings_principal += assets.withdraw_savings(params.annual_savings_spent, params.savings_minimum_balance)

  # ---- Now Roth IRA ----
  # Spend some fixed amount of Roth
  cashflow.roth_withdrawal += assets.withdraw_roth_no_penalty(age, params.annual_roth_spent)
  #  add Roth earnings
  assets.appreciate_roth(params.ira_annual_yield)

  # --- Now Trad IRA / 401k ----
  assets.appreciate_traditional_ira(params.ira_annual_yield)
  # Fixed Trad IRA draw down
  if (age >= params.trad_ira_drawdown_age_start):
    cashflow.trad_ira_withdrawal += params.trad_ira_drawdown
    assets.withdraw_trad_ira(params.trad_ira_drawdown)
    if (age < 60):
      # 10% tax penalty if taking money out of trad IRA before age 59.5
      cashflow.trad_ira_penalty -= 0.1 * cashflow.trad_ira_withdrawal
  # Required Minimum Distributions
  rmd = trad_ira_calculate_rmd(age, assets.traditional_ira_funds)
  if (rmd > 0):
    print(f"Trad IRA RMD: ${rmd:,.0f}")
    if (rmd > cashflow.trad_ira_withdrawal):
      cashflow.trad_ira_rmd = (rmd - cashflow.trad_ira_withdrawal)
      assets.withdraw_trad_ira(cashflow.trad_ira_rmd)
  # Trad IRA is taxable as ordinary income
  annual_income.traditional_ira_distributions += cashflow.trad_ira_withdrawal
  annual_income.traditional_ira_distributions += cashflow.trad_ira_rmd


  # --- Now taxable brokerage ---
  dividends_earned = assets.brokerage_holdings.total_value() * params.brokerage_dividend_yield
  dividends_to_reinvest = dividends_earned * params.dividend_reinvestment
  print(f"Brokerage value ${assets.brokerage_holdings.total_value():,.0f}, Dividends earned ${dividends_earned:,.0f}, will reinvest ${dividends_to_reinvest:,.0f}")
  annual_income.qualified_dividends = params.brokerage_dividend_qualified_portion * dividends_earned
  annual_income.nonqualified_dividends = (1-params.brokerage_dividend_qualified_portion) * dividends_earned
  # Reinvest dividends
  assets.brokerage_holdings.buy_amount(purchase_date, dividends_to_reinvest)
  cashflow.dividends += (dividends_earned * (1 - params.dividend_reinvestment))
  # Now increase the price for next year (asset growth)
  assets.brokerage_holdings.appreciate_for_asset_growth(params.brokerage_asset_increase)
  # And adjust for inflation
  print(f"Brokerage funds after dividends, gains: {assets.brokerage_holdings}")

  taxes = annual_income.calculate_all_taxes()
  print(annual_income)
  print(f"Taxes before selling brokerage funds: {taxes}")
  print(cashflow)

  # This is how much we need to earn to hit target ACA_MAGI
  if (age < 65):
    agi_shortfall = params.target_aca_magi - taxes.aca_magi
    if (agi_shortfall > 0):
      print(f"Need to increase ACA MAGI by ${agi_shortfall:,.0f} to reach target AGI of ${params.target_aca_magi:,.0f} ")
      # Now sell enough from taxable brokerage to reach target AGI
      (sale_cap_gains, sale_proceeds) = assets.brokerage_holdings.sell_target_capital_gains(agi_shortfall)
      annual_income.capital_gains_lt = sale_cap_gains
      cashflow.brokerage_principal += sale_proceeds
    else:
      print(f"ACA MAGI reached, not selling brokerage")
  else:
    print(f"Reached Medicare age")
    spend_shortfall = params.general_spending_target - cashflow.total()
    print(f"Missing ${spend_shortfall:,.0f} to reach spend target of ${params.general_spending_target:,.0f} ")
    if (spend_shortfall > 0):
      trad_withdrawal = assets.withdraw_trad_ira(spend_shortfall)
      cashflow.trad_ira_withdrawal += trad_withdrawal
      annual_income.traditional_ira_distributions += trad_withdrawal
      # TODO ! Here we have a recursive problem calculating taxes to find amount needed to withdraw which will cost more taxes!


  # At this point, tax-affecting cashflows are determined. Compute and pay taxes
  taxes = annual_income.calculate_all_taxes()
  print(f"Taxes with capital gains: {taxes}")
  cashflow.taxes -= (taxes.federal_taxes + taxes.new_york_taxes)

  # Medical Insurance Costs
  health_insurance_estimate : HealthInsuranceEstimate = annual_income.calculate_ny_health_insurance()
  cashflow.health_insurance -= health_insurance_estimate.annual_premium
  print(f"Health Insurance: {health_insurance_estimate}")

  cashflow.general_spending -= params.general_spending_target
  print(f"Target general spending: ${params.general_spending_target}. Net Cashflow: ${cashflow.total():,.0f}")

  # Invest back extra money or withdraw more
  extra_money = cashflow.total()
  money_missing = -extra_money
  if (money_missing > 0):
    print(f"WARNING! Shortfall of ${extra_money:,.0f}. Taking ${money_missing:,.0f} out of Savings")
    savings_withdrawn = assets.withdraw_savings(money_missing, params.savings_minimum_balance)
    cashflow.savings_principal += savings_withdrawn
    still_missing = money_missing - savings_withdrawn
    if (still_missing > 0):
      # Roth fallback
      roth_withdrawal = assets.withdraw_roth_no_penalty(age, still_missing)
      cashflow.roth_withdrawal += roth_withdrawal
      if (roth_withdrawal < still_missing):
        print(f"ERROR! RAN OUT OF MONEY!!!")
        raise ValueError(f"Ran out of money in year {year} (age {age})!")
  else:
    # Have some extra proceeds, put it back into brokerage funds
    assets.brokerage_holdings.buy_amount(purchase_date, extra_money)
    cashflow.brokerage_principal -= extra_money

  # ------- End of year inflation --------
  assets.apply_inflation(params.inflation)

  print(f"Final Net Cashflow ${cashflow.total():,.0f}. {cashflow}")
  print(f"Final Assets: {assets}")
  print(f"Final Assets Taxable State: {assets.get_assets_taxable()}")
  if (abs(cashflow.total()) > 1):
    raise ValueError("End of year cashflow is non-zero, indicating coding error!")

  return AnnualData(year, age, copy.deepcopy(annual_income),
                    copy.deepcopy(taxes), copy.deepcopy(cashflow),
                    copy.deepcopy(assets))



def run_to_age(params : Parameters, assets: Assets, target_age: int):
  """Run the retirement simulation to the given age, with the starting assets"""
  annual_data = []
  year = 2026
  age = 46
  while age < target_age:
    year += 1
    age +=1
    try:
      this_year = process_year(year, age, params, assets)
      annual_data.append(this_year)
    except ValueError as e:
      print(e)
      break
  return annual_data



if __name__ == '__main__':
  #holdings = HoldingsCsvLoader.load_from_file("Normalized_Holdings_2026-12-11.csv")
  #holdings._current_fund_price = 100.0
  #print(holdings)
  holdings = BaseHoldings(cost_basis=450_000, unrealized_gains=260_000)

  params = Parameters()
  params.annual_roth_spent = 0
  params.annual_savings_spent = 15_000*0
  params.savings_minimum_balance = 50_000
  params.general_spending_target = 60_000
  #params.target_aca_magi = 62_000 * 0
  params.target_aca_magi = 43_000
  params.ss_claiming_age = 70

  assets = Assets()
  assets.savings_funds = 200_000
  assets.brokerage_holdings = holdings
  assets.roth_ira_original_contribution = 90_000
  assets.roth_ira_gains = 100_000
  assets.traditional_ira_funds = 700_000

  x = run_to_age(params, assets, 85)


  # target_proceeds = 50_000
  # current_date = date(2027,1,1)
  # holdings.current_fund_price = 100.0
  # for i in range(21):
  #   (total_gains, total_proceeds) = holdings.sell_target_capital_gains(40_000, target_proceeds)
  #   amount_to_reinvest = total_proceeds - target_proceeds
  #   holdings.buy_amount(current_date, amount_to_reinvest)
  #   print(holdings)
  #   # Go to next year, funds gain value
  #   current_date = current_date + relativedelta(years=1)
  #   holdings.current_fund_price = holdings.current_fund_price * 1.05
