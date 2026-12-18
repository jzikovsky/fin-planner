import contextlib
from dataclasses import fields
import io
import tkinter as tk
from tkinter import ttk
from typing import Annotated, get_args, get_origin, get_type_hints

from holdings import BaseHoldings
from retirement import Assets, Parameters, run_to_age
from taxes import FieldSpec

TARGET_AGE = 65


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


def _build_initial_assets() -> Assets:
  return Assets(
    savings_funds=200_000,
    roth_ira_original_contribution=90_000,
    roth_ira_gains=100_000,
    traditional_ira_funds=0,
    brokerage_holdings=BaseHoldings(cost_basis=450_000, unrealized_gains=260_000),
  )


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

    container = ttk.Frame(root, padding=14)
    container.grid(row=0, column=0, sticky="nsew")
    container.columnconfigure(0, weight=1)
    container.rowconfigure(1, weight=1)

    grid_frame = ttk.Frame(container)
    grid_frame.grid(row=0, column=0, sticky="ew")
    grid_frame.columnconfigure(1, weight=1, minsize=260)

    for row_idx, (name, field_type, spec) in enumerate(self._field_specs):
      self._meta[name] = (field_type, spec)
      initial_val: int | float = (
        int(round(spec.default)) if field_type is int else float(spec.default)
      )
      self._values[name] = initial_val

      label = ttk.Label(grid_frame, text=spec.label)
      label.grid(row=row_idx, column=0, sticky="w", padx=(0, 12), pady=3)

      scale = ttk.Scale(
        grid_frame,
        from_=spec.min_val,
        to=spec.max_val,
        orient=tk.HORIZONTAL,
        length=260,
        takefocus=True,
        command=lambda raw, n=name: self._on_slider_move(n, raw),
      )
      scale.grid(row=row_idx, column=1, sticky="ew", padx=(0, 12), pady=3)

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
      entry.grid(row=row_idx, column=2, sticky="e", pady=3)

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

    # Bottom results section with two side-by-side tables
    tables_frame = ttk.Frame(container)
    tables_frame.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
    tables_frame.columnconfigure(0, weight=1)
    tables_frame.columnconfigure(1, weight=1)
    tables_frame.rowconfigure(0, weight=1)

    self._assets_rows: list[tuple[str, str]] = [
      ("savings_funds", "Savings Funds"),
      ("roth_ira_original_contribution", "Roth IRA Original Contrib"),
      ("roth_ira_gains", "Roth IRA Gains"),
      ("traditional_ira_funds", "Traditional IRA Funds"),
      ("brokerage_holdings", "Brokerage Holdings"),
    ]
    self._taxable_rows: list[tuple[str, str]] = [
      ("tax_free", "Tax Free"),
      ("capital_gains", "Capital Gains"),
      ("ordinary_income", "Ordinary Income"),
      ("total", "Total"),
    ]

    assets_frame = ttk.LabelFrame(
      tables_frame,
      text=f"Resulting Assets (Age {TARGET_AGE})",
      padding=8,
    )
    assets_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    assets_frame.columnconfigure(0, weight=1)
    assets_frame.rowconfigure(0, weight=1)
    self._assets_tree = self._create_table(
      assets_frame,
      heading_left="Asset",
      heading_right="Value",
      rows=self._assets_rows,
      height=5,
    )

    taxable_frame = ttk.LabelFrame(
      tables_frame,
      text=f"Assets by Taxable Breakdown (Age {TARGET_AGE})",
      padding=8,
    )
    taxable_frame.grid(row=0, column=1, sticky="nsew")
    taxable_frame.columnconfigure(0, weight=1)
    taxable_frame.rowconfigure(0, weight=1)
    self._taxable_tree = self._create_table(
      taxable_frame,
      heading_left="Tax Bucket",
      heading_right="Value",
      rows=self._taxable_rows,
      height=5,
      bold_row_ids={"total"},
    )

    self._status_var = tk.StringVar(value="")
    self._status_label = ttk.Label(
      container,
      textvariable=self._status_var,
      foreground="#b00020",
    )
    self._status_label.grid(row=2, column=0, sticky="w", pady=(8, 0))

    self._recalculate()

  def _create_table(
    self,
    parent: ttk.LabelFrame,
    heading_left: str,
    heading_right: str,
    rows: list[tuple[str, str]],
    height: int,
    bold_row_ids: set[str] | None = None,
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
    tree.column("item", anchor="w", width=185, stretch=True)
    tree.column("value", anchor="e", width=115, stretch=False)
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
    for row_id, label in self._assets_rows:
      self._assets_tree.item(row_id, values=(label, "--"))
    for row_id, label in self._taxable_rows:
      self._taxable_tree.item(row_id, values=(label, "--"))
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
      params = Parameters(**parsed_values)
      assets = _build_initial_assets()
      with contextlib.redirect_stdout(io.StringIO()):
        run_to_age(params, assets, TARGET_AGE)
    except ValueError as exc:
      self._clear_results(str(exc))
      return

    self._status_var.set("")
    taxable = assets.get_assets_taxable()

    asset_values = {
      "savings_funds": f"${assets.savings_funds:,.0f}",
      "roth_ira_original_contribution": f"${assets.roth_ira_original_contribution:,.0f}",
      "roth_ira_gains": f"${assets.roth_ira_gains:,.0f}",
      "traditional_ira_funds": f"${assets.traditional_ira_funds:,.0f}",
      "brokerage_holdings": f"${assets.brokerage_funds():,.0f}",
    }
    for row_id, label in self._assets_rows:
      self._assets_tree.item(row_id, values=(label, asset_values[row_id]))

    taxable_values = {
      "tax_free": f"${taxable.tax_free:,.0f}",
      "capital_gains": f"${taxable.capital_gains:,.0f}",
      "ordinary_income": f"${taxable.ordinary_income:,.0f}",
      "total": f"${taxable.total():,.0f}",
    }
    for row_id, label in self._taxable_rows:
      self._taxable_tree.item(row_id, values=(label, taxable_values[row_id]))


def main() -> None:
  root = tk.Tk()
  RetirementPlannerApp(root)
  root.mainloop()


if __name__ == "__main__":
  main()
