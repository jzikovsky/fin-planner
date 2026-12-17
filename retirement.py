from dataclasses import dataclass, field, fields
from datetime import date
from dateutil.relativedelta import relativedelta

from holdings import Holdings, HoldingsCsvLoader
from taxes import AnnualIncome, AnnualTaxes

"""Parameters for computing returns and choosing actions"""
@dataclass
class Parameters:
  # -- Financial Params ---
  # Assumed overall inflation multiplier (reduces yields).
  inflation: float = 0.02
  inflation_multiplier: float = 1.02

  # Assumed savings interest rate, nominal (not inflation-adjusted)
  savings_interest_rate_nominal: float = 0.035
  # Estimated dividend yield from brokerage funds
  brokerage_dividend_yield: float = 0.02
  # 80% of the brokerage dividends are considered Qualified (taxed like capital gains)
  brokerage_dividend_qualified_portion: float = 0.8
  # Estimated annual asset price increase (not including Dividends) = capital gains. Not inflation adjusted
  brokerage_asset_increase: float = 0.05
  # Overall compounded annual yield % for investments in Trad IRA / 401k. Adjusted for inflation
  ira_annual_yield: float = 0.07

  # --- Spending Algorithm ---
  # AGI target that still allows 0-premium ACA bronze plan
  target_agi: float = 43_000.0
  # Dollars to take out of ROTH IRA (non-penalty distrib only) and spend
  annual_roth_spent: float = 2_000.0
  # Dollars to take out of savings and spend
  annual_savings_spent: float = 1_000.0
  # Fraction of savings interest income to be returned to savings. 0 = spend all of it.
  savings_interest_reinvestment: float = 1.0
  # Fraction of dividends auto-reinvested. 0 = spend all of it
  dividend_reinvestment: float = 0.0

  # Target amount to be spent annually (after tax)
  annual_spending_target: float = 50_000.0



@dataclass
class Assets:
  """Assets held at any point in time"""
  # Dollar amount in regular taxable savings accounts or CDs etc.
  savings_funds: float = 0
  # Dollar amount originally contributed to Roth (can be withdrawn tax-free). NOTE: 90k is the max 2012-2026.
  roth_ira_original_contribution: float= 0
  # Dollar value that the roth IRA has gained (cannot withdraw before age 59.5 without penalty)
  roth_ira_gains: float= 0
  # Dollar amount in Traditional IRA / rolled over from 401k (tax-free until withdrawal)
  traditional_ira_funds: float= 0
  # List of share holdings in the brokerage fund
  brokerage_holdings: Holdings = field(default_factory=Holdings)

  def brokerage_funds(self):
    """Dollar value of the assets in the taxable brokerage account"""
    return self.brokerage_holdings.total_value()

  def roth_ira_total(self):
    return self.roth_ira_gains + self.roth_ira_original_contribution

  def __str__(self) -> str:
    lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self) if f.name != "brokerage_holdings"]
    return "Assets(" + "; ".join(lines) + f"; brokerage_holdings: ${self.brokerage_funds():,.0f})"


@dataclass
class AnnualCashFlow:
  """ Cash Flow ins and Outs.
      Positive for incoming, negative for outgoing.
      Does not include assets growing in value if not realized
  """
  savings_interest: float = 0
  savings_principal: float = 0
  roth_withdrawal: float = 0
  dividends: float = 0
  brokerage_principal: float = 0
  trad_ira_withdrawal: float = 0
  taxes: float = 0
  # General spending, not included in other categories
  general_spending: float = 0

  def total(self) -> float:
    return sum(getattr(self, f.name) for f in fields(self))
  def __str__(self) -> str:
     lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self)]
     return "AnnualCashFlow(" + "; ".join(lines) + ")"


# ====================================================================================
def process_year(year:int, age:int, params:Parameters, assets:Assets):
  """Advance the clock by one year.
   - Withdraw funds as described by parameters.
   - Calculate investment earnings 
   """
  print(f"===== Starting year {year}, age {age} =====")
  # Actual amount spent on things
  cashflow = AnnualCashFlow()
  # Income earned for tax purposes
  annual_income = AnnualIncome(year, age)
  purchase_date = date(year, 1, 1)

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
  cashflow.savings_principal += params.annual_savings_spent
  assets.savings_funds -= params.annual_savings_spent
  assets.savings_funds /= params.inflation_multiplier
  print(f"Savings: Spent ${params.annual_savings_spent:,.0f}, Remaining Balance ${assets.savings_funds:,.0f}")

  # ---- Now Roth IRA ----
  if (age > 59.5):
    # Can spend the gains without penalty
    cashflow.roth_withdrawal = min(params.annual_roth_spent, (assets.roth_ira_original_contribution + assets.roth_ira_gains))
    # Always spend original contribution FIRST
    contribution_spend = min(cashflow.roth_withdrawal, assets.roth_ira_original_contribution)
    assets.roth_ira_original_contribution -= contribution_spend
    # Then the gains (still not taxable!)
    gains_spend = cashflow.roth_withdrawal - contribution_spend
    assets.roth_ira_gains -= gains_spend
  else:
    # Can only spend original contribution
    cashflow.roth_withdrawal = min(params.annual_roth_spent, assets.roth_ira_original_contribution)
    assets.roth_ira_original_contribution -= cashflow.roth_withdrawal

  # Now add Roth earnings
  new_roth_gains = assets.roth_ira_total() * params.ira_annual_yield
  assets.roth_ira_gains += new_roth_gains
  # Degrade for inflation
  assets.roth_ira_original_contribution /= params.inflation_multiplier
  assets.roth_ira_gains /= params.inflation_multiplier
  print(f"Roth IRA: Spent ${cashflow.roth_withdrawal:,.0f}. Balance: ${assets.roth_ira_original_contribution:,.0f} contrib, ${assets.roth_ira_gains:,.0f} gains")

  # --- Now Trad IRA / 401k ----
  assets.traditional_ira_funds *= (1 + params.ira_annual_yield - params.inflation)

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
  assets.brokerage_holdings.current_fund_price *= (1 + params.brokerage_asset_increase - params.inflation)

  taxes = annual_income.calculate_all_taxes()
  print(annual_income)
  print(f"Taxes before selling brokerage funds: {taxes}")
  print(cashflow)
  # This is how much we need to earn to hit target AGI
  agi_shortfall = params.target_agi - taxes.agi
  print(f"Need to increase AGI by ${agi_shortfall:,.0f} to reach target AGI of ${params.target_agi:,.0f} ")
  # Now sell enough from taxable brokerage to reach target AGI
  (sale_cap_gains, sale_proceeds) = assets.brokerage_holdings.sell_target_capital_gains(agi_shortfall)
  annual_income.capital_gains_lt = sale_cap_gains
  cashflow.brokerage_principal += sale_proceeds

  # At this point, cashflows are determined. Compute and pay taxes
  taxes = annual_income.calculate_all_taxes()
  print(f"Taxes with capital gains: {taxes}")
  cashflow.taxes -= (taxes.federal_taxes + taxes.new_york_taxes)
  cashflow.general_spending -= params.annual_spending_target
  print(f"Target general spending: ${params.annual_spending_target}. Net Cashflow: ${cashflow.total():,.0f}")

  # Invest back extra money or withdraw more
  extra_money = cashflow.total()
  if (extra_money < 0):
    print(f"WARNING! Shortfall of ${extra_money:,.0f}. Taking money out of Savings")
    assets.savings_funds += extra_money
    cashflow.savings_principal -= extra_money
  else:
    assets.brokerage_holdings.buy_amount(purchase_date, extra_money)
    cashflow.brokerage_principal -= extra_money

  print(f"Final Net Cashflow ${cashflow.total():,.0f}. {cashflow}")
  print(f"Final Assets: {assets}")
  if (abs(cashflow.total()) > 1):
    raise ValueError("End of year cashflow is non-zero, indicating coding error!")




if __name__ == '__main__':
  holdings = HoldingsCsvLoader.load_from_file("Normalized_Holdings_2026-12-11.csv")
  holdings.current_fund_price = 100.0
  print(holdings)

  params = Parameters()
  params.annual_roth_spent = 000
  params.annual_savings_spent = 000

  assets = Assets()
  assets.savings_funds = 200_000
  assets.brokerage_holdings = holdings
  assets.roth_ira_original_contribution = 90_000
  assets.roth_ira_gains = 100_000
  assets.traditional_ira_funds = 0

  year = 2026
  age = 46
  for i in range(5):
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

