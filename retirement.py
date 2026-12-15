from dataclasses import dataclass, field
from datetime import date
from dateutil.relativedelta import relativedelta

from holdings import Holdings, HoldingsCsvLoader
from taxes import AnnualIncome, AnnualTaxes

"""Parameters for computing returns and choosing actions"""
@dataclass
class Parameters:
  # -- Financial Params ---
  # Assumed overall inflation (reduces yields).
  inflation: float = 0.02
  # Assumed savings interest rate, nominal (not inflation-adjusted)
  savings_interest_rate_nominal: float = 0.035
  # Estimated dividend yield from brokerage funds
  brokerage_dividend_yield: float = 0.02
  # 80% of the brokerage dividends are considered Qualified (taxed like capital gains)
  brokerage_dividend_qualified_portion: float = 0.8
  # Estimated annual asset price increase (not including Dividends) = capital gains. Not inflation adjusted
  brokerage_asset_increase: float = 0.05
  # Overall compounded annual yield % for investments in Trad IRA / 401k
  traditional_ira_annual_yield: float = 0.07

  # --- Spending Algorithm ---
  # AGI target that still allows 0-premium ACA bronze plan
  target_agi: float = 43_000.0
  # Dollars to take out of ROTH IRA (non-penalty distrib only)
  annual_roth_withdrawal: float = 2_000.0
  # Dollars to take out of savings
  annual_savings_withdrawal: float = 1_000.0
  # Fraction of savings interest income to be returned to savings. 0 = spend all of it.
  savings_interest_reinvestment: float = 0.0
  # Target amount to be spent annually (after tax)
  annual_spending_target: float = 50_000.0



@dataclass
class Assets:
  """Assets held at any point in time"""
  # Dollar amount in regular taxable savings accounts or CDs etc.
  savings_funds: float = 0
  # Dollar amount in taxable brokerage funds, invested
  brokerage_funds: float= 0
  # Total value of funds in Roth IRA
  roth_ira_total: float= 0
  # Dollar amount originally contributed to Roth (can be withdrawn tax-free). NOTE: 90k is the max 2012-2026.
  roth_ira_original_contribution: float= 0
  # Dollar amount in Traditional IRA / rolled over from 401k (tax-free until withdrawal)
  traditional_ira_funds: float= 0
  # List of share holdings in the brokerage fund
  brokerage_holdings: Holdings = field(default_factory=Holdings)


# ====================================================================================
def process_year(year:int, age:int, params:Parameters, assets:Assets):
  """Advance the clock by one year.
   - Withdraw funds as described by parameters.
   - Calculate investment earnings 
   """
  print(f"===== Starting year {year}, age {age} =====")
  gross_income = 0
  annual_income = AnnualIncome(year, age)

  # First, the basic savings fund
  interest_earned = assets.savings_funds * params.savings_interest_rate_nominal
  interest_saved = interest_earned * params.savings_interest_reinvestment



if __name__ == '__main__':
  holdings = HoldingsCsvLoader.load_from_file("Normalized_Holdings_2026-12-11.csv")
  holdings.current_fund_price = 101.0
  print(holdings)

  params = Parameters()
  assets = Assets()
  year = 2026
  age = 46
  for i in range(21):
    year += 1
    age +=1
    process_year(year, age, params, assets)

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

