from dataclasses import dataclass, fields, field

from holdings import BaseHoldings


@dataclass
class AssetsByTaxable:
  """Return"""
  # Assets that can be withdrawn with no tax (e.g. savings, Roth)
  tax_free : float = 0
  # Assets subject to capital gains (taxable brokerage gains, dividends, 2nd house appreciation)
  capital_gains: float = 0
  # Assets subject to ordinary income tax on withdrawl (Tradition IRA, 401k)
  ordinary_income: float = 0

  def total(self) -> float:
    return sum(getattr(self, f.name) for f in fields(self))

  def estimate_post_tax_value(self) -> float:
    return self.tax_free + 0.85 * self.capital_gains + 0.8 * self.ordinary_income;

  def __str__(self) -> str:
    lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self)]
    return f"AssetsByTaxable(Total: ${self.total():,.0f}; " + "; ".join(lines) + ")"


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
  brokerage_holdings: BaseHoldings = field(default_factory=BaseHoldings)

  def brokerage_funds(self):
    """Dollar value of the assets in the taxable brokerage account"""
    return self.brokerage_holdings.total_value()

  def roth_ira_total(self):
    return self.roth_ira_gains + self.roth_ira_original_contribution

  def appreciate_roth(self, annual_yield:float):
    new_roth_gains = self.roth_ira_total() * annual_yield
    self.roth_ira_gains += new_roth_gains
    print(f"Roth IRA appreciates by ${new_roth_gains:,.0f} for a new balance of ${self.roth_ira_total():,.0f} ")

  def appreciate_traditional_ira(self, annual_yield:float):
    new_gains = self.traditional_ira_funds * annual_yield
    self.traditional_ira_funds += new_gains
    print(f"Traditional IRA appreciates by ${new_gains:,.0f} for a new balance of ${self.traditional_ira_funds:,.0f} ")

  def withdraw_savings(self, amount:float, minimum_balance:float):
    """  Withdraw from savings, up to what is available """
    if (amount < 0):
      raise ValueError("Amount must be > 0")
    if self.savings_funds < minimum_balance or amount == 0:
      return 0
    # Don't draw below the specified min amount
    available_room = self.savings_funds - minimum_balance
    actual_withdrawal = min(available_room, amount)
    self.savings_funds -= actual_withdrawal
    print(f"Withdrew ${actual_withdrawal:,.0f} from Savings, wanted ${amount:,.0f}")
    return actual_withdrawal

  def withdraw_trad_ira(self, amount:float):
    if (amount < 0):
      raise ValueError("Amount must be > 0")
    if amount == 0:
      return 0
    actual_withdrawal = min(self.traditional_ira_funds, amount)
    self.traditional_ira_funds -= actual_withdrawal
    print(f"Withdrew ${actual_withdrawal:,.0f} from Trad IRA, balance remaining ${self.traditional_ira_funds:,.0f} ")
    return actual_withdrawal

  def withdraw_roth_no_penalty(self, age:int, amount:float) -> float:
    """
      Withdraw from Roth but not if it would incur a 10% penalty
      Returns the actual amount withdrawn
    """
    if (amount < 0):
      raise ValueError("Amount must be > 0")
    if amount == 0:
      return 0
    if (age > 59.5):
      # At this age, can spend the gains without penalty
      # But max of what you all have
      actual_withdrawal = min(amount, (self.roth_ira_original_contribution + self.roth_ira_gains))
      # Always spend original contribution FIRST
      contribution_spend = min(actual_withdrawal, self.roth_ira_original_contribution)
      self.roth_ira_original_contribution -= contribution_spend
      # Then the gains (still not taxable!)
      gains_spend = actual_withdrawal - contribution_spend
      self.roth_ira_gains -= gains_spend
    else:
      # Can only spend original contribution
      actual_withdrawal = min(amount, self.roth_ira_original_contribution)
      self.roth_ira_original_contribution -= actual_withdrawal
    print(f"Withdrew ${actual_withdrawal:,.0f} from Roth, wanted ${amount:,.0f}")
    return actual_withdrawal

  def apply_inflation(self, inflation_rate):
    """Degrade values of all assets due to inflation"""
    print(f"Assets before inflation: {self}")
    inflation_multiplier = 1 + inflation_rate
    self.savings_funds /= inflation_multiplier
    self.roth_ira_original_contribution /= inflation_multiplier
    self.roth_ira_gains /= inflation_multiplier
    self.brokerage_holdings.depreciate_for_inflation(inflation_rate)
    self.traditional_ira_funds /= inflation_multiplier
    print(f"Assets after inflation: {self}")


  def get_assets_taxable(self):
    taxable = AssetsByTaxable()
    taxable.tax_free += self.savings_funds
    taxable.tax_free += self.roth_ira_original_contribution
    taxable.tax_free += self.roth_ira_gains
    taxable.tax_free += self.brokerage_holdings.total_cost_basis()
    taxable.capital_gains  += (self.brokerage_holdings.total_value() - self.brokerage_holdings.total_cost_basis())
    taxable.ordinary_income += self.traditional_ira_funds
    return taxable

  def __str__(self) -> str:
    lines = [f"{f.name}: ${getattr(self, f.name):,.0f}" for f in fields(self) if f.name != "brokerage_holdings"]
    return "Assets(" + "; ".join(lines) + f"; brokerage_holdings: ${self.brokerage_funds():,.0f})"
