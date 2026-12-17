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


@dataclass
class Holdings:
  """Holdings of multiple lots of the same fund"""
  # List of share holdings in the brokerage fund
  lots: list[Lot] = field(default_factory=list)

  # Current share price of the single fund.
  current_fund_price: float = 100.0

  def total_cost_basis(self) -> float:
    """Total dollar amount paid for all holdings"""
    return sum(lot.shares * lot.price_paid_per_share for lot in self.lots)

  def total_value(self) -> float:
    """Total holdings value at current price"""
    return sum(lot.shares * self.current_fund_price for lot in self.lots)

  def __str__(self) -> str:
    return f"Holdings ({len(self.lots)} lots, Total Value: ${self.total_value():,.2f}, Total Cost: ${self.total_cost_basis():,.2f}):"

  def buy_amount(self, date_to_buy, amount_to_buy:float):
    """Buy a new lot at the current price and date"""
    if (amount_to_buy < 0):
      raise ValueError("Amount to buy must be > 0")
    if (amount_to_buy == 0):
      return
    shares_to_buy = amount_to_buy / self.current_fund_price
    newLot = Lot(date_to_buy, shares_to_buy, self.current_fund_price)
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
      potential_proceeds = lot.shares * self.current_fund_price
      potential_gains = potential_proceeds - (lot.shares * lot.price_paid_per_share)
      if (total_gains + potential_gains > target_gains):
        # Partial sale of the last lot
        shares_to_sell = (target_gains - total_gains) / (self.current_fund_price - lot.price_paid_per_share)
        partial_lot = copy.copy(lot)
        partial_lot.shares -= shares_to_sell
        total_proceeds += shares_to_sell * self.current_fund_price
        total_gains += shares_to_sell * (self.current_fund_price - lot.price_paid_per_share)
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
    print(f"Sold {sold_shares} shares at ${self.current_fund_price:,.2f} in {sold_lots} lots for proceeds of ${total_proceeds:,.2f} and capital gains of ${total_gains:,.2f}")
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
