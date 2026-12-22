import contextlib
from dataclasses import fields
import io
import tkinter as tk
from tkinter import ttk
from typing import Annotated, get_args, get_origin, get_type_hints

from holdings import BaseHoldings
from retirement import AnnualData, Parameters, run_to_age
from assets import Assets
from taxes import FieldSpec

TARGET_AGE = 90


def _extract_field_specs(cls: type) -> list[tuple[str, type, FieldSpec]]:
  """Read (field_name, field_type, FieldSpec) from Annotated hints on cls."""
  hints = get_type_hints(cls, include_extras=True)
  result: list[tuple[str, type, FieldSpec]] = []

  for dc_field in fields(cls):
    hint = hints[dc_field.name]
    if get_origin(hint) is Annotated:
      args = get_args(hint)
      field_type = args[0]
      spec = next((a for a in args[1:] if isinstance(a, FieldSpec)), None)
    else:
      field_type = hint
      spec = None

    if spec is None:
      spec = FieldSpec(
        label=dc_field.name.replace("_", " ").title(),
        min_val=0.0,
        max_val=100_000.0,
        step=1.0 if field_type is int else 100.0,
        default=0.0,
      )
    result.append((dc_field.name, field_type, spec))

  return result


def _format_value(value: int | float, field_type: type) -> str:
  if field_type is int:
    return str(int(round(value)))
  rounded = round(float(value), 4)
  if rounded.is_integer():
    return str(int(rounded))
  return f"{rounded:.4f}".rstrip("0").rstrip(".")


def _format_dollars(value: float) -> str:
  rounded = round(value)
  if rounded < 0:
    return f"-${abs(rounded):,.0f}"
  return f"${rounded:,.0f}"


def _build_initial_assets() -> Assets:
  return Assets(
    savings_funds=200_000,
    roth_ira_original_contribution=90_000,
    roth_ira_gains=100_000,
    traditional_ira_funds=700_000,
    brokerage_holdings=BaseHoldings(cost_basis=450_000, unrealized_gains=260_000),
  )


def _asset_breakdown_values(assets: Assets) -> dict[str, float]:
  cost_basis = assets.brokerage_holdings.total_cost_basis()
  total_brokerage = assets.brokerage_funds()
  return {
    "savings_funds": assets.savings_funds,
    "roth_ira_original_contribution": assets.roth_ira_original_contribution,
    "roth_ira_gains": assets.roth_ira_gains,
    "traditional_ira_funds": assets.traditional_ira_funds,
    "brokerage_holdings": total_brokerage,
    "brokerage_cost_basis": cost_basis,
    "brokerage_unrealized_gains": total_brokerage - cost_basis,
    "total_assets": assets.get_assets_taxable().total(),
  }


class RetirementPlannerApp:
  def __init__(self, root: tk.Tk) -> None:
    self.root = root
    self.root.title(f"Retirement Planner (Run to Age {TARGET_AGE})")
    self.root.resizable(True, True)
    self.root.columnconfigure(0, weight=1)
    self.root.rowconfigure(0, weight=1)

    self._updating = False
    self._field_specs = _extract_field_specs(Parameters)
    self._entries: dict[str, ttk.Entry] = {}
    self._entry_vars: dict[str, tk.StringVar] = {}
    self._scales: dict[str, ttk.Scale] = {}
    self._values: dict[str, int | float] = {}
    self._meta: dict[str, tuple[type, FieldSpec]] = {}
    self._annual_data: list[AnnualData] = []
    self._selected_age: int = TARGET_AGE

    container = ttk.Frame(root, padding=12)
    container.grid(row=0, column=0, sticky="nsew")
    container.columnconfigure(0, weight=1)
    container.rowconfigure(3, weight=1)

    # Parameter sliders arranged in 2 columns to keep total window height compact.
    grid_frame = ttk.Frame(container)
    grid_frame.grid(row=0, column=0, sticky="ew")
    grid_frame.columnconfigure(1, weight=1, minsize=180)
    grid_frame.columnconfigure(4, weight=1, minsize=180)

    half = (len(self._field_specs) + 1) // 2
    for idx, (name, field_type, spec) in enumerate(self._field_specs):
      self._meta[name] = (field_type, spec)
      initial_val: int | float = (
        int(round(spec.default)) if field_type is int else float(spec.default)
      )
      self._values[name] = initial_val

      col_block = 0 if idx < half else 1
      row_idx = idx if idx < half else idx - half
      col_offset = col_block * 3
      left_pad = (20, 10) if col_block == 1 else (0, 10)

      label = ttk.Label(grid_frame, text=spec.label)
      label.grid(row=row_idx, column=col_offset, sticky="w", padx=left_pad, pady=2)

      scale = ttk.Scale(
        grid_frame,
        from_=spec.min_val,
        to=spec.max_val,
        orient=tk.HORIZONTAL,
        length=190,
        takefocus=True,
        command=lambda raw, n=name: self._on_slider_move(n, raw),
      )
      scale.grid(row=row_idx, column=col_offset + 1, sticky="ew", padx=(0, 8), pady=2)

      # Focus slider on click and move by spec.step on arrow / navigation keys.
      scale.bind("<Button-1>", lambda _e, s=scale: s.focus_set())
      scale.bind("<Left>", lambda _e, n=name: self._on_slider_step(n, -1))
      scale.bind("<Down>", lambda _e, n=name: self._on_slider_step(n, -1))
      scale.bind("<Right>", lambda _e, n=name: self._on_slider_step(n, 1))
      scale.bind("<Up>", lambda _e, n=name: self._on_slider_step(n, 1))
      scale.bind("<Prior>", lambda _e, n=name: self._on_slider_step(n, 5))
      scale.bind("<Next>", lambda _e, n=name: self._on_slider_step(n, -5))
      scale.bind("<Home>", lambda _e, n=name: self._on_slider_jump(n, to_max=False))
      scale.bind("<End>", lambda _e, n=name: self._on_slider_jump(n, to_max=True))

      var = tk.StringVar(value=_format_value(initial_val, field_type))
      entry = ttk.Entry(grid_frame, textvariable=var, width=10, justify="right")
      entry.grid(row=row_idx, column=col_offset + 2, sticky="e", pady=2)

      entry.bind("<KeyRelease>", lambda _e, n=name: self._on_entry_change(n))
      entry.bind("<FocusOut>", lambda _e, n=name: self._on_entry_commit(n))
      entry.bind("<Return>", lambda _e, n=name: self._on_entry_commit(n))
      entry.bind("<Up>", lambda _e, n=name: self._on_slider_step(n, 1))
      entry.bind("<Down>", lambda _e, n=name: self._on_slider_step(n, -1))

      self._scales[name] = scale
      self._entry_vars[name] = var
      self._entries[name] = entry

    # Initialize slider positions after all widgets exist to avoid premature callbacks.
    self._updating = True
    try:
      for name, _field_type, spec in self._field_specs:
        clamped = min(max(float(self._values[name]), spec.min_val), spec.max_val)
        self._scales[name].set(clamped)
    finally:
      self._updating = False

    # Age 65 summary tables (2 side-by-side tables)
    tables_frame = ttk.Frame(container)
    tables_frame.grid(row=1, column=0, sticky="ew", pady=(10, 0))
    tables_frame.columnconfigure(0, weight=1)
    tables_frame.columnconfigure(1, weight=1)

    self._assets_rows: list[tuple[str, str]] = [
      ("savings_funds", "Savings Funds"),
      ("roth_ira_original_contribution", "Roth IRA Original Contrib"),
      ("roth_ira_gains", "Roth IRA Gains"),
      ("traditional_ira_funds", "Traditional IRA Funds"),
      ("brokerage_holdings", "Brokerage Holdings"),
      ("brokerage_cost_basis", "  Cost Basis"),
      ("brokerage_unrealized_gains", "  Unrealized Gains"),
    ]
    self._taxable_rows: list[tuple[str, str]] = [
      ("tax_free", "Tax Free"),
      ("capital_gains", "Capital Gains"),
      ("ordinary_income", "Ordinary Income"),
      ("total", "Total"),
      ("post_tax_total", "Post-Tax Total"),
    ]

    assets_frame = ttk.LabelFrame(
      tables_frame,
      text=f"Resulting Assets (Age {TARGET_AGE})",
      padding=6,
    )
    assets_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    assets_frame.columnconfigure(0, weight=1)
    assets_frame.rowconfigure(0, weight=1)
    self._assets_tree = self._create_table(
      assets_frame,
      heading_left="Asset",
      heading_right="Value",
      rows=self._assets_rows,
      height=7,
    )

    taxable_frame = ttk.LabelFrame(
      tables_frame,
      text=f"Assets by Taxable Breakdown (Age {TARGET_AGE})",
      padding=6,
    )
    taxable_frame.grid(row=0, column=1, sticky="nsew")
    taxable_frame.columnconfigure(0, weight=1)
    taxable_frame.rowconfigure(0, weight=1)
    self._taxable_tree = self._create_table(
      taxable_frame,
      heading_left="Tax Bucket",
      heading_right="Value",
      rows=self._taxable_rows,
      height=7,
      bold_row_ids={"total"},
    )

    # Slider to select an individual simulated age/year
    age_frame = ttk.Frame(container)
    age_frame.grid(row=2, column=0, sticky="ew", pady=(10, 0))
    age_frame.columnconfigure(1, weight=1)

    ttk.Label(age_frame, text="Selected Year / Age:").grid(
      row=0, column=0, sticky="w", padx=(0, 10)
    )
    self._age_scale = ttk.Scale(
      age_frame,
      from_=47,
      to=TARGET_AGE,
      orient=tk.HORIZONTAL,
      takefocus=True,
      command=self._on_age_slider_move,
    )
    self._age_scale.grid(row=0, column=1, sticky="ew", padx=(0, 10))
    self._age_scale.bind("<Button-1>", lambda _e: self._age_scale.focus_set())
    self._age_scale.bind("<Left>", lambda _e: self._on_age_step(-1))
    self._age_scale.bind("<Down>", lambda _e: self._on_age_step(-1))
    self._age_scale.bind("<Right>", lambda _e: self._on_age_step(1))
    self._age_scale.bind("<Up>", lambda _e: self._on_age_step(1))
    self._age_scale.bind("<Prior>", lambda _e: self._on_age_step(5))
    self._age_scale.bind("<Next>", lambda _e: self._on_age_step(-5))
    self._age_scale.bind("<Home>", lambda _e: self._on_age_jump(to_max=False))
    self._age_scale.bind("<End>", lambda _e: self._on_age_jump(to_max=True))

    self._age_label_var = tk.StringVar(value=f"Age {TARGET_AGE}")
    ttk.Label(
      age_frame,
      textvariable=self._age_label_var,
      font=("Segoe UI", 9, "bold"),
      width=18,
      anchor="e",
    ).grid(row=0, column=2, sticky="e")

    # 4 detail tables for the selected year (income, taxes, cashflow, assets)
    detail_frame = ttk.Frame(container)
    detail_frame.grid(row=3, column=0, sticky="nsew", pady=(8, 0))
    for col in range(4):
      detail_frame.columnconfigure(col, weight=1)
    detail_frame.rowconfigure(0, weight=1)

    self._year_income_rows: list[tuple[str, str]] = [
      ("employment_income", "Employment Income"),
      ("taxable_interest", "Taxable Interest"),
      ("nonqualified_dividends", "Non-Qual Dividends"),
      ("qualified_dividends", "Qualified Dividends"),
      ("traditional_ira_distributions", "Trad IRA Distrib"),
      ("capital_gains_lt", "LT Capital Gains"),
      ("net_rental_income", "Net Rental Income"),
      ("rental_capital_depreciation", "Rental Depreciation"),
      ("social_security_benefits", "Social Security"),
    ]
    self._year_taxes_rows: list[tuple[str, str]] = [
      ("agi", "AGI"),
      ("aca_magi", "ACA MAGI"),
      ("federal_taxable_income", "Fed Taxable Income"),
      ("federal_taxes", "Federal Taxes"),
      ("new_york_taxes", "New York Taxes"),
      ("total_taxes", "Total Taxes"),
    ]
    self._year_cashflow_rows: list[tuple[str, str]] = [
      ("social_security", "Social Security"),
      ("savings_interest", "Savings Interest"),
      ("savings_principal", "Savings Principal"),
      ("roth_withdrawal", "Roth Withdrawal"),
      ("dividends", "Dividends"),
      ("brokerage_principal", "Brokerage Principal"),
      ("trad_ira_withdrawal", "Trad IRA Withdrawal"),
      ("trad_ira_rmd", "Trad IRA RMD"),
      ("trad_ira_penalty", "Trad IRA Penalty"),
      ("taxes", "Taxes"),
      ("health_insurance", "Health Insurance"),
      ("general_spending", "General Spending"),
      ("total", "Net Cash Flow"),
    ]
    self._year_assets_rows: list[tuple[str, str]] = [
      ("savings_funds", "Savings Funds"),
      ("roth_ira_original_contribution", "Roth Orig Contrib"),
      ("roth_ira_gains", "Roth IRA Gains"),
      ("traditional_ira_funds", "Trad IRA Funds"),
      ("brokerage_holdings", "Brokerage Holdings"),
      ("brokerage_cost_basis", "  Cost Basis"),
      ("brokerage_unrealized_gains", "  Unrealized Gains"),
      ("total_assets", "Total Assets"),
    ]

    self._year_income_tree = self._create_detail_panel(
      detail_frame,
      col=0,
      title="Income",
      heading_left="Source",
      rows=self._year_income_rows,
    )
    self._year_taxes_tree = self._create_detail_panel(
      detail_frame,
      col=1,
      title="Taxes",
      heading_left="Metric",
      rows=self._year_taxes_rows,
      bold_row_ids={"total_taxes"},
    )
    self._year_cashflow_tree = self._create_detail_panel(
      detail_frame,
      col=2,
      title="Cash Flow",
      heading_left="Item",
      rows=self._year_cashflow_rows,
      bold_row_ids={"total"},
    )
    self._year_assets_tree = self._create_detail_panel(
      detail_frame,
      col=3,
      title="Assets (EOY)",
      heading_left="Asset",
      rows=self._year_assets_rows,
      bold_row_ids={"total_assets"},
      pad_right=0,
    )

    self._status_var = tk.StringVar(value="")
    self._status_label = ttk.Label(
      container,
      textvariable=self._status_var,
      foreground="#b00020",
    )
    self._status_label.grid(row=4, column=0, sticky="w", pady=(8, 0))

    self._recalculate()

  def _create_detail_panel(
    self,
    parent: ttk.Frame,
    col: int,
    title: str,
    heading_left: str,
    rows: list[tuple[str, str]],
    bold_row_ids: set[str] | None = None,
    pad_right: int = 8,
  ) -> ttk.Treeview:
    frame = ttk.LabelFrame(parent, text=title, padding=6)
    frame.grid(row=0, column=col, sticky="nsew", padx=(0, pad_right))
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    return self._create_table(
      frame,
      heading_left=heading_left,
      heading_right="Value",
      rows=rows,
      height=11,
      bold_row_ids=bold_row_ids,
      left_width=135,
      right_width=95,
    )

  def _create_table(
    self,
    parent: ttk.LabelFrame,
    heading_left: str,
    heading_right: str,
    rows: list[tuple[str, str]],
    height: int,
    bold_row_ids: set[str] | None = None,
    left_width: int = 185,
    right_width: int = 115,
  ) -> ttk.Treeview:
    tree = ttk.Treeview(
      parent,
      columns=("item", "value"),
      show="headings",
      height=height,
      selectmode="none",
    )
    tree.heading("item", text=heading_left, anchor="w")
    tree.heading("value", text=heading_right, anchor="e")
    tree.column("item", anchor="w", width=left_width, stretch=True)
    tree.column("value", anchor="e", width=right_width, stretch=False)
    tree.tag_configure("total", font=("Segoe UI", 9, "bold"))

    bold_ids = bold_row_ids or set()
    for row_id, label in rows:
      tags = ("total",) if row_id in bold_ids else ()
      tree.insert("", "end", iid=row_id, values=(label, "--"), tags=tags)

    tree.grid(row=0, column=0, sticky="nsew")
    return tree

  def _apply_slider_value(self, name: str, raw_val: float) -> None:
    field_type, spec = self._meta[name]
    val = raw_val
    if spec.step > 0:
      val = round((val - spec.min_val) / spec.step) * spec.step + spec.min_val
    val = min(max(val, spec.min_val), spec.max_val)

    typed_val: int | float = int(round(val)) if field_type is int else round(val, 4)
    self._values[name] = typed_val

    self._updating = True
    try:
      self._scales[name].set(val)
      self._entry_vars[name].set(_format_value(typed_val, field_type))
    finally:
      self._updating = False

    self._recalculate()

  def _on_slider_move(self, name: str, raw_val: str) -> None:
    if self._updating:
      return
    self._apply_slider_value(name, float(raw_val))

  def _on_slider_step(self, name: str, delta_steps: int) -> str:
    _field_type, spec = self._meta[name]
    step = spec.step if spec.step > 0 else 1.0
    current = float(self._values[name])
    self._apply_slider_value(name, current + delta_steps * step)
    return "break"

  def _on_slider_jump(self, name: str, to_max: bool) -> str:
    _field_type, spec = self._meta[name]
    self._apply_slider_value(name, spec.max_val if to_max else spec.min_val)
    return "break"

  def _apply_age_value(self, raw_age: float) -> None:
    if not self._annual_data:
      return
    min_age = self._annual_data[0].age
    max_age = self._annual_data[-1].age
    age = int(min(max(round(raw_age), min_age), max_age))
    self._selected_age = age

    self._updating = True
    try:
      self._age_scale.set(age)
    finally:
      self._updating = False

    self._update_selected_year_tables()

  def _on_age_slider_move(self, raw_val: str) -> None:
    if self._updating:
      return
    self._apply_age_value(float(raw_val))

  def _on_age_step(self, delta: int) -> str:
    if not self._annual_data:
      return "break"
    self._apply_age_value(self._selected_age + delta)
    return "break"

  def _on_age_jump(self, to_max: bool) -> str:
    if not self._annual_data:
      return "break"
    target = self._annual_data[-1].age if to_max else self._annual_data[0].age
    self._apply_age_value(target)
    return "break"

  def _parse_entry(self, name: str) -> int | float | None:
    field_type, _spec = self._meta[name]
    raw = self._entry_vars[name].get().strip().replace(",", "").replace("$", "")
    if not raw:
      return None
    try:
      return int(raw) if field_type is int else float(raw)
    except ValueError:
      return None

  def _on_entry_change(self, name: str) -> None:
    if self._updating:
      return

    parsed = self._parse_entry(name)
    if parsed is None:
      self._clear_results(f"Invalid number for {self._meta[name][1].label}")
      return

    _field_type, spec = self._meta[name]
    self._values[name] = parsed

    self._updating = True
    try:
      clamped = min(max(float(parsed), spec.min_val), spec.max_val)
      self._scales[name].set(clamped)
    finally:
      self._updating = False

    self._recalculate()

  def _on_entry_commit(self, name: str) -> None:
    if self._updating:
      return
    parsed = self._parse_entry(name)
    field_type, _spec = self._meta[name]
    if parsed is not None:
      self._updating = True
      try:
        self._entry_vars[name].set(_format_value(parsed, field_type))
      finally:
        self._updating = False

  def _clear_year_tables(self) -> None:
    self._age_label_var.set("--")
    for tree, rows in (
      (self._year_income_tree, self._year_income_rows),
      (self._year_taxes_tree, self._year_taxes_rows),
      (self._year_cashflow_tree, self._year_cashflow_rows),
      (self._year_assets_tree, self._year_assets_rows),
    ):
      for row_id, label in rows:
        tree.item(row_id, values=(label, "--"))

  def _clear_results(self, message: str) -> None:
    self._annual_data = []
    for row_id, label in self._assets_rows:
      self._assets_tree.item(row_id, values=(label, "--"))
    for row_id, label in self._taxable_rows:
      self._taxable_tree.item(row_id, values=(label, "--"))
    self._clear_year_tables()
    self._status_var.set(message)

  def _update_selected_year_tables(self) -> None:
    if not self._annual_data:
      self._clear_year_tables()
      return

    entry = next(
      (d for d in self._annual_data if d.age == self._selected_age),
      self._annual_data[-1],
    )
    self._age_label_var.set(f"Age {entry.age} (Year {entry.year})")

    for row_id, label in self._year_income_rows:
      val = getattr(entry.income, row_id)
      self._year_income_tree.item(row_id, values=(label, _format_dollars(val)))

    tax_values = {
      "agi": entry.taxes.agi,
      "aca_magi": entry.taxes.aca_magi,
      "federal_taxable_income": entry.taxes.federal_taxable_income,
      "federal_taxes": entry.taxes.federal_taxes,
      "new_york_taxes": entry.taxes.new_york_taxes,
      "total_taxes": entry.taxes.federal_taxes + entry.taxes.new_york_taxes,
    }
    for row_id, label in self._year_taxes_rows:
      self._year_taxes_tree.item(row_id, values=(label, _format_dollars(tax_values[row_id])))

    for row_id, label in self._year_cashflow_rows:
      val = entry.cashflow.total() if row_id == "total" else getattr(entry.cashflow, row_id)
      self._year_cashflow_tree.item(row_id, values=(label, _format_dollars(val)))

    asset_values = _asset_breakdown_values(entry.assets_eoy)
    for row_id, label in self._year_assets_rows:
      self._year_assets_tree.item(row_id, values=(label, _format_dollars(asset_values[row_id])))

  def _recalculate(self) -> None:
    parsed_values: dict[str, int | float] = {}
    for name, field_type, spec in self._field_specs:
      parsed = self._parse_entry(name)
      if parsed is None:
        self._clear_results(f"Invalid number for {spec.label}")
        return
      parsed_values[name] = int(parsed) if field_type is int else float(parsed)

    try:
      params = Parameters(**parsed_values)
      assets = _build_initial_assets()
      with contextlib.redirect_stdout(io.StringIO()):
        annual_data = run_to_age(params, assets, TARGET_AGE)
    except ValueError as exc:
      self._clear_results(str(exc))
      return

    self._status_var.set("")
    self._annual_data = annual_data
    taxable = assets.get_assets_taxable()

    asset_values = _asset_breakdown_values(assets)
    for row_id, label in self._assets_rows:
      self._assets_tree.item(row_id, values=(label, _format_dollars(asset_values[row_id])))

    taxable_values = {
      "tax_free": _format_dollars(taxable.tax_free),
      "capital_gains": _format_dollars(taxable.capital_gains),
      "ordinary_income": _format_dollars(taxable.ordinary_income),
      "total": _format_dollars(taxable.total()),
      "post_tax_total": _format_dollars(taxable.estimate_post_tax_value())
    }
    for row_id, label in self._taxable_rows:
      self._taxable_tree.item(row_id, values=(label, taxable_values[row_id]))

    if self._annual_data:
      min_age = self._annual_data[0].age
      max_age = self._annual_data[-1].age
      self._selected_age = min(max(self._selected_age, min_age), max_age)
      self._updating = True
      try:
        self._age_scale.configure(from_=min_age, to=max_age)
        self._age_scale.set(self._selected_age)
      finally:
        self._updating = False

    self._update_selected_year_tables()


def main() -> None:
  root = tk.Tk()
  RetirementPlannerApp(root)
  root.mainloop()


if __name__ == "__main__":
  main()
