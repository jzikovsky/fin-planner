import copy
import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


@dataclass
class Lot:
  """Represents a lot of shares of the funds purchased at a particular time"""
  # Date the shares were bought
  date_acquired: date
  # Number of shares
  shares: float
  # Price paid per share (cost basis = price * shares)
  price_paid_per_share: float

  @property
  def cost_basis(self) -> float:
    """Total cost basis for this individual lot."""
    return self.shares * self.price_paid_per_share

  def __str__(self) -> str:
    return (
      f"{self.date_acquired}: {self.shares:.4f} shares @ ${self.price_paid_per_share:.2f}"
    )

@dataclass()
class BaseHoldings:
  """
   Basic simplified holdings / taxable funds container.
   Does not track individual lots.
   Uses average cost selling method.
  """

  # Amount paid in dollars (inflation-adjusted)
  cost_basis: float= 0

  # Amount not yet taxed in capital gains.
  unrealized_gains: float= 0

  def total_cost_basis(self) -> float:
    """Total dollar amount paid for all holdings"""
    return self.cost_basis

  def total_value(self) -> float:
    """Total holdings value at current price"""
    return self.cost_basis + self.unrealized_gains

  def total_unrealized_gains(self) -> float:
    return (self.total_value() - self.total_cost_basis())

  def __str__(self) -> str:
    return f"Holdings(Total Value=${self.total_value():,.0f}; Cost Basis=${self.total_cost_basis():,.0f}; Unrealized Gains=${self.total_unrealized_gains():,.0f}; )"

  def appreciate_for_asset_growth(self, appreciation_fraction):
    """Make the assets appreciate by the given percentage (e.g. 0.05 for 5% asset growth)"""
    self.unrealized_gains += (self.total_value() * appreciation_fraction)

  def depreciate_for_inflation(self, inflation_fraction):
    """Reduce the value of the assets to account for inflation"""
    self.cost_basis /= (1 + inflation_fraction)
    self.unrealized_gains /= (1 + inflation_fraction)

  def buy_amount(self, purchase_date, amount: float):
    """Purchase new shares"""
    if (amount > 0):
      self.cost_basis += amount
      print(f"Bought ${amount:,.0f} of funds. Assets after: {self}")
    # No gains yet, so unrealized_gains is unchanged

  def sell_target_capital_gains(self, target_gains) -> tuple[float,float]:
    """
     Sell assets so as to produce the given capital gains (if possible).
     Uses an average cost approximation
     returns (actual_gains, total_proceeds)
    """
    if self.total_value() < 0.01:
      return (0, 0)
    print(f"Assets before selling: {self}")
    # Gains per cost basis
    gains_per_cost_basis = self.unrealized_gains / self.cost_basis
    # Amount we can actually do
    actual_gains = min(self.unrealized_gains, target_gains)
    # Keep the same average cost per sale
    cost_basis_of_sale = actual_gains / gains_per_cost_basis
    total_proceeds = cost_basis_of_sale + actual_gains
    self.unrealized_gains -= actual_gains
    self.cost_basis -= cost_basis_of_sale
    print(f"Sold ${total_proceeds:,.0f} with capital gains of ${actual_gains:,.0f}")
    print(f"Assets after selling: {self}")
    return (actual_gains, total_proceeds)




@dataclass
class Holdings(BaseHoldings):
  """Holdings of multiple lots of the same fund"""
  # List of share holdings in the brokerage fund
  lots: list[Lot] = field(default_factory=list)
  # Current share price of the single fund.
  _current_fund_price: float = 100.0

  def appreciate_for_asset_growth(self, appreciation_fraction):
    """Make the assets appreciate by the given percentage (e.g. 0.05 for 5% asset growth)"""
    self._current_fund_price *= (1 + appreciation_fraction)

  def depreciate_for_inflation(self, inflation_fraction):
    """Reduce the value of the assets to account for inflation"""
    self._current_fund_price /= (1 + inflation_fraction)

  def total_cost_basis(self) -> float:
    """Total dollar amount paid for all holdings"""
    return sum(lot.shares * lot.price_paid_per_share for lot in self.lots)

  def total_value(self) -> float:
    """Total holdings value at current price"""
    return sum(lot.shares * self._current_fund_price for lot in self.lots)

  def __str__(self) -> str:
    return f"Holdings ({len(self.lots)} lots, Total Value: ${self.total_value():,.2f}, Total Cost: ${self.total_cost_basis():,.2f}):"

  def buy_amount(self, date_to_buy, amount_to_buy:float):
    """Buy a new lot at the current price and date"""
    if (amount_to_buy < 0):
      raise ValueError("Amount to buy must be > 0")
    if (amount_to_buy == 0):
      return
    shares_to_buy = amount_to_buy / self._current_fund_price
    newLot = Lot(date_to_buy, shares_to_buy, self._current_fund_price)
    self.lots.append(newLot)
    print(f"Bought ${amount_to_buy:,.2f} in {newLot}")

  def sell_target_capital_gains(self, target_gains) -> tuple[float,float]:
    """ Sell shares to a target capital gains amount
     Returns (total_gains, total_proceeds)"""
    # TODO: method for sorting
    total_gains = 0
    total_proceeds = 0
    sold_lots = 0
    sold_shares = 0

    # Sort lots starting with those with highest relative capital gains = lowest price per share
    sorted_lots = sorted(self.lots, key=lambda l: l.price_paid_per_share * +1)
    final_lots = list()
    for lot in sorted_lots:
      if (total_gains >= target_gains):
        # All sold, copy the remaining items
        final_lots.append(lot)
        continue

      # Try selling the lot
      potential_proceeds = lot.shares * self._current_fund_price
      potential_gains = potential_proceeds - (lot.shares * lot.price_paid_per_share)
      if (total_gains + potential_gains > target_gains):
        # Partial sale of the last lot
        shares_to_sell = (target_gains - total_gains) / (self._current_fund_price - lot.price_paid_per_share)
        partial_lot = copy.copy(lot)
        partial_lot.shares -= shares_to_sell
        total_proceeds += shares_to_sell * self._current_fund_price
        total_gains += shares_to_sell * (self._current_fund_price - lot.price_paid_per_share)
        sold_lots += 0.5
        sold_shares += shares_to_sell
        final_lots.append(partial_lot)
        #print(f"  Partially selling {shares_to_sell} shares of lot {lot}")
      else:
        # Lot is fully sold, so is not copied to new list
        total_gains += potential_gains
        total_proceeds += potential_proceeds
        sold_lots += 1
        sold_shares += lot.shares
        #print(f"  Selling lot {lot}. Gains {total_gains}")
    print(f"Sold {sold_shares} shares at ${self._current_fund_price:,.2f} in {sold_lots} lots for proceeds of ${total_proceeds:,.2f} and capital gains of ${total_gains:,.2f}")
    # Finally, replace the list
    self.lots = final_lots
    return (total_gains, total_proceeds)


class HoldingsCsvLoader:
  """Loads share lot records from a CSV file into a Holdings object."""

  @staticmethod
  def load_from_file(file_path: str | Path) -> Holdings:
    """Read a CSV file and return a populated Holdings instance."""
    lots: list[Lot] = []

    with open(file_path, mode="r", encoding="utf-8-sig", newline="") as file:
      reader = csv.DictReader(file)
      for row in reader:
        lot = Lot(
            date_acquired=date.fromisoformat(row["Acquired date"].strip()),
            shares=float(row["Shares"]),
            price_paid_per_share=float(row["Price Paid Per Share"]),
        )
        lots.append(lot)

    return Holdings(lots=lots)


if __name__ == '__main__':
  holdings = BaseHoldings(cost_basis=10_000, unrealized_gains=20_000)
  for i in range(10):
    x = holdings.sell_target_capital_gains(1_000)
    print(x)


  # holdings = BaseHoldings(cost_basis=10_124, unrealized_gains=172_809)
  # x = holdings.sell_target_capital_gains(32_331)
  # print(x)

    #Need to increase ACA MAGI by $32,331 to reach target AGI of $43,000
    #Assets before selling: Holdings(Total Value=$182,933; Cost Basis=$10,124; Unrealized Gains=$172,809; )
    #Sold $584,202 with capital gains of $32,331