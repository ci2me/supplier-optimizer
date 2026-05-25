"""Pyomo model: select suppliers to minimise cost within budget and constraints."""

from dataclasses import dataclass
from typing import Any

from pyomo.environ import (
    Binary,
    ConcreteModel,
    Constraint,
    Objective,
    Param,
    Set,
    SolverFactory,
    Var,
    minimize,
    value,
)


@dataclass
class Supplier:
    name: str
    price: float
    delivery_days: int
    quality_score: float


@dataclass
class SolveResult:
    success: bool
    message: str
    selected: list[Supplier]
    total_cost: float
    avg_quality: float
    max_delivery: int


def solve(
    suppliers: list[Supplier],
    budget: float,
    min_avg_quality: float,
    max_delivery_days: int,
) -> SolveResult:
    """
    Minimise total cost subject to:
      - total price <= budget
      - average quality of selected suppliers >= min_avg_quality
      - each selected supplier delivers within max_delivery_days
    """
    if not suppliers:
        return SolveResult(
            success=False,
            message="Add at least one supplier.",
            selected=[],
            total_cost=0.0,
            avg_quality=0.0,
            max_delivery=0,
        )

    n = len(suppliers)
    prices = [s.price for s in suppliers]
    delivery = [s.delivery_days for s in suppliers]
    quality = [s.quality_score for s in suppliers]
    big_m = max(delivery) + 1 if delivery else 1000

    model = ConcreteModel(name="supplier_selection")
    model.I = Set(initialize=range(n))

    model.price = Param(model.I, initialize=lambda m, i: prices[i])
    model.delivery = Param(model.I, initialize=lambda m, i: delivery[i])
    model.quality = Param(model.I, initialize=lambda m, i: quality[i])

    model.x = Var(model.I, domain=Binary)

    model.obj = Objective(
        expr=sum(model.price[i] * model.x[i] for i in model.I),
        sense=minimize,
    )

    model.budget = Constraint(
        expr=sum(model.price[i] * model.x[i] for i in model.I) <= budget
    )

    # Average quality >= min_avg_quality  <=>  sum((q_i - min) * x_i) >= 0
    model.quality_rule = Constraint(
        expr=sum(
            (model.quality[i] - min_avg_quality) * model.x[i] for i in model.I
        )
        >= 0
    )

    def delivery_limit(m, i):
        return m.delivery[i] <= max_delivery_days + big_m * (1 - m.x[i])

    model.delivery_limits = Constraint(model.I, rule=delivery_limit)

    model.at_least_one = Constraint(
        expr=sum(model.x[i] for i in model.I) >= 1
    )

    solver = SolverFactory("glpk")
    if not solver.available():
        return SolveResult(
            success=False,
            message="GLPK solver not found. Install GLPK and ensure it is on PATH.",
            selected=[],
            total_cost=0.0,
            avg_quality=0.0,
            max_delivery=0,
        )

    result = solver.solve(model, tee=False)
    term = str(result.solver.termination_condition).lower()

    if "optimal" not in term and "feasible" not in term:
        return SolveResult(
            success=False,
            message=f"No feasible solution ({result.solver.termination_condition}). "
            "Try relaxing budget, quality, or delivery constraints.",
            selected=[],
            total_cost=0.0,
            avg_quality=0.0,
            max_delivery=0,
        )

    selected = [suppliers[i] for i in model.I if value(model.x[i]) > 0.5]
    total_cost = sum(s.price for s in selected)
    avg_quality = (
        sum(s.quality_score for s in selected) / len(selected) if selected else 0.0
    )
    max_del = max((s.delivery_days for s in selected), default=0)

    return SolveResult(
        success=True,
        message="Optimal subset found.",
        selected=selected,
        total_cost=total_cost,
        avg_quality=avg_quality,
        max_delivery=max_del,
    )


def parse_suppliers(rows: list[dict[str, Any]]) -> list[Supplier]:
    """Build Supplier list from form/API payloads."""
    out: list[Supplier] = []
    for row in rows:
        name = str(row.get("name", "")).strip()
        if not name:
            continue
        out.append(
            Supplier(
                name=name,
                price=float(row["price"]),
                delivery_days=int(row["delivery_days"]),
                quality_score=float(row["quality_score"]),
            )
        )
    return out
