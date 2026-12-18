from dataclasses import fields
import tkinter as tk
from tkinter import ttk
from typing import Annotated, get_args, get_origin, get_type_hints

from taxes import (
  AnnualIncome,
  FieldSpec,
  calculate_federal_tax,
  calculate_new_york_tax,
  calculate_ny_health_insurance,
)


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
  rounded = round(float(value), 2)
  if rounded.is_integer():
    return str(int(rounded))
  return f"{rounded:.2f}"


class TaxCalculatorApp:
  def __init__(self, root: tk.Tk) -> None:
    self.root = root
    self.root.title("2026 Federal & NY State Tax Calculator (Single)")
    self.root.resizable(False, False)

    self._updating = False
    self._field_specs = _extract_field_specs(AnnualIncome)
    self._entries: dict[str, tk.Entry] = {}
    self._entry_vars: dict[str, tk.StringVar] = {}
    self._scales: dict[str, ttk.Scale] = {}
    self._values: dict[str, int | float] = {}
    self._meta: dict[str, tuple[type, FieldSpec]] = {}

    container = ttk.Frame(root, padding=14)
    container.grid(row=0, column=0, sticky="nsew")

    grid_frame = ttk.Frame(container)
    grid_frame.grid(row=0, column=0, sticky="ew")
    grid_frame.columnconfigure(1, minsize=260)

    for row_idx, (name, field_type, spec) in enumerate(self._field_specs):
      self._meta[name] = (field_type, spec)
      initial_val: int | float = (
        int(round(spec.default)) if field_type is int else float(spec.default)
      )
      self._values[name] = initial_val

      label = ttk.Label(grid_frame, text=spec.label)
      label.grid(row=row_idx, column=0, sticky="w", padx=(0, 12), pady=4)

      scale = ttk.Scale(
        grid_frame,
        from_=spec.min_val,
        to=spec.max_val,
        orient=tk.HORIZONTAL,
        length=260,
        takefocus=True,
        command=lambda raw, n=name: self._on_slider_move(n, raw),
      )
      scale.grid(row=row_idx, column=1, sticky="ew", padx=(0, 12), pady=4)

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
      entry = ttk.Entry(grid_frame, textvariable=var, width=14, justify="right")
      entry.grid(row=row_idx, column=2, sticky="e", pady=4)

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

    # Bottom result box
    result_frame = ttk.LabelFrame(container, text="2026 Tax & Health Insurance Summary", padding=10)
    result_frame.grid(row=1, column=0, sticky="ew", pady=(12, 0))
    result_frame.columnconfigure(1, weight=1)

    self._agi_var = tk.StringVar()
    self._aca_magi_var = tk.StringVar()
    self._taxable_var = tk.StringVar()
    self._fed_tax_var = tk.StringVar()
    self._ny_tax_var = tk.StringVar()
    self._total_tax_var = tk.StringVar()
    self._effective_tax_rate = tk.StringVar()
    self._health_plan_var = tk.StringVar()
    self._health_premium_var = tk.StringVar()
    self._total_costs_var = tk.StringVar()
    self._net_income_var = tk.StringVar()

    summary_rows = [
      ("Adjusted Gross Income (AGI):", self._agi_var, False),
      ("ACA MAGI:", self._aca_magi_var, False),
      ("Federal Taxable Income:", self._taxable_var, False),
      ("Federal Tax Owing:", self._fed_tax_var, True),
      ("New York State Tax Owing:", self._ny_tax_var, True),
      ("Total Tax Owing:", self._total_tax_var, True),
      ("Effective Tax Rate:", self._effective_tax_rate, True),
      ("NY Health Insurance Plan:", self._health_plan_var, False),
      ("Annual Health Premium (After Subsidy):", self._health_premium_var, True),
      ("Total Annual Costs:", self._total_costs_var, True),
      ("Net Income:", self._net_income_var, True),

    ]

    for idx, (caption, var, bold) in enumerate(summary_rows):
      font = ("Segoe UI", 10, "bold") if bold else ("Segoe UI", 9)
      ttk.Label(result_frame, text=caption, font=font).grid(
        row=idx,
        column=0,
        sticky="w",
        padx=(0, 12),
        pady=2,
      )
      ttk.Entry(
        result_frame,
        textvariable=var,
        state="readonly",
        justify="right",
        width=22,
        font=font,
      ).grid(row=idx, column=1, sticky="e", pady=2)

    self._status_var = tk.StringVar(value="")
    self._status_label = ttk.Label(
      result_frame,
      textvariable=self._status_var,
      foreground="#b00020",
    )
    self._status_label.grid(
      row=len(summary_rows),
      column=0,
      columnspan=2,
      sticky="w",
      pady=(6, 0),
    )

    self._recalculate()

  def _apply_slider_value(self, name: str, raw_val: float) -> None:
    field_type, spec = self._meta[name]
    val = raw_val
    if spec.step > 0:
      val = round((val - spec.min_val) / spec.step) * spec.step + spec.min_val
    val = min(max(val, spec.min_val), spec.max_val)

    typed_val: int | float = int(round(val)) if field_type is int else round(val, 2)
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

  def _clear_results(self, message: str) -> None:
    for var in (
      self._agi_var,
      self._taxable_var,
      self._fed_tax_var,
      self._ny_tax_var,
      self._total_tax_var,
      self._health_plan_var,
      self._health_premium_var,
    ):
      var.set("--")
    self._status_var.set(message)

  def _recalculate(self) -> None:
    parsed_values: dict[str, int | float] = {}
    for name, field_type, spec in self._field_specs:
      parsed = self._parse_entry(name)
      if parsed is None:
        self._clear_results(f"Invalid number for {spec.label}")
        return
      parsed_values[name] = int(parsed) if field_type is int else float(parsed)

    try:
      income = AnnualIncome(**parsed_values)
      taxes = calculate_federal_tax(income)
      calculate_new_york_tax(income, taxes)
      health = calculate_ny_health_insurance(taxes.agi, income.age)
    except ValueError as exc:
      self._clear_results(str(exc))
      return

    self._status_var.set("")
    self._agi_var.set(f"${taxes.agi:,.2f}")
    self._aca_magi_var.set(f"${taxes.aca_magi:,.2f}")
    self._taxable_var.set(f"${taxes.federal_taxable_income:,.2f}")
    self._fed_tax_var.set(f"${taxes.federal_taxes:,.2f}")
    self._ny_tax_var.set(f"${taxes.new_york_taxes:,.2f}")
    total_taxes = taxes.federal_taxes + taxes.new_york_taxes
    self._total_tax_var.set(f"${total_taxes :,.2f}")
    tax_rate = (total_taxes / taxes.agi) if taxes.agi > 0 else 0
    self._effective_tax_rate.set(f"{tax_rate:.2%}")
    self._health_plan_var.set(health.plan.value)
    self._health_premium_var.set(
      f"${health.annual_premium:,.2f} (${health.monthly_premium:,.2f}/mo)"
    )
    total_costs = health.annual_premium + taxes.federal_taxes + taxes.new_york_taxes
    self._total_costs_var.set(f"${total_costs:,.2f}")
    self._net_income_var.set(f"${taxes.agi - total_costs:,.2f}")


def main() -> None:
  root = tk.Tk()
  TaxCalculatorApp(root)
  root.mainloop()


if __name__ == "__main__":
  main()
