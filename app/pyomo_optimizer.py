"""Лексикографическое целевое программирование по § 6.4 Papathanasiou и Ploskas."""
from fractions import Fraction
from math import isclose
from threading import Lock
from typing import Any

import pyomo.environ as pyo
from pyomo.opt import TerminationCondition

from .deviations import contribution

_SOLVER_LOCK = Lock()
Record = dict[str, Any]


class OptimizationError(RuntimeError):
    """Решатель недоступен или не смог подтвердить оптимальность."""


def build_model(cars: list[Record], goals: list[Record]) -> pyo.ConcreteModel:
    """Создаёт MILP с бинарным выбором машины и непрерывными отклонениями."""
    if not cars:
        raise ValueError('Модель требует хотя бы одного допустимого автомобиля')
    m = pyo.ConcreteModel(name='DreamCar LGP')
    m.cars = pyo.RangeSet(0, len(cars) - 1)
    soft = {g['key']: g for g in goals if not g['hard'] and g['weight'] > 0}
    m.goals = pyo.Set(initialize=soft.keys(), ordered=True)
    m.levels = pyo.Set(initialize=sorted({g['priority'] for g in soft.values()}), ordered=True)
    m.x = pyo.Var(m.cars, domain=pyo.Binary)
    m.choose_one = pyo.Constraint(expr=sum(m.x[i] for i in m.cars) == 1)
    m.d_minus = pyo.Var(m.goals, domain=pyo.NonNegativeReals)
    m.d_plus = pyo.Var(m.goals, domain=pyo.NonNegativeReals)
    m.balance = pyo.ConstraintList()
    m.hard_limits = pyo.ConstraintList()

    # x выбирает одну строку матрицы характеристик. Отклонения измеряются
    # в исходных единицах, например в рублях для цены и в годах для возраста.
    for goal in goals:
        j, target = goal['key'], goal['target']
        if j not in soft and not goal['hard']:
            continue
        actual = sum(cars[i]['values'][j] * m.x[i] for i in m.cars)
        if goal['hard']:
            if goal['direction'] == 'le':
                m.hard_limits.add(actual <= target)
            elif goal['direction'] == 'ge':
                m.hard_limits.add(actual >= target)
            else:
                m.hard_limits.add(actual == target)
        else:
            m.balance.add(actual + m.d_minus[j] - m.d_plus[j] == target)

    m.fixed_optima = pyo.ConstraintList()
    return m


def cost(model: pyo.ConcreteModel, group: list[Record]) -> Any:
    """Сумма взвешенных нормированных отклонений одного приоритета."""
    terms = []
    for goal in group:
        j = goal['key']
        if goal['direction'] == 'le':
            unwanted = model.d_plus[j]
        elif goal['direction'] == 'ge':
            unwanted = model.d_minus[j]
        else:
            unwanted = model.d_minus[j] + model.d_plus[j]
        terms.append(goal['weight'] * unwanted / goal['scale'])
    return sum(terms)


def _solve(solver: Any, model: pyo.ConcreteModel) -> int:
    """Возвращает индекс выбранного автомобиля только после доказательства оптимальности."""
    result = solver.solve(model, load_solutions=False)
    status = result.solver.termination_condition
    if status != TerminationCondition.optimal:
        raise OptimizationError(f'HiGHS не нашёл оптимум: {status}')
    model.solutions.load_from(result)
    chosen = [i for i in model.cars if pyo.value(model.x[i]) > 0.5]
    if len(chosen) != 1:
        raise OptimizationError('Решатель не вернул единственный выбранный автомобиль')
    return chosen[0]


def optimize(cars: list[Record], goals: list[Record]) -> tuple[list[Record], list[Record]]:
    """Защищает общие ресурсы HiGHS при одновременных запросах."""
    with _SOLVER_LOCK:
        return _optimize_locked(cars, goals)


def _optimize_locked(cars: list[Record], goals: list[Record]) -> tuple[list[Record], list[Record]]:
    """Последовательно решает уровни и сохраняет все равноценные варианты."""
    model = build_model(cars, goals)
    solver = pyo.SolverFactory('appsi_highs')
    if not solver.available(exception_flag=False):
        raise OptimizationError('Решатель HiGHS недоступен.')
    solver.options['mip_feasibility_tolerance'] = 1e-9
    solver.options['mip_rel_gap'] = 0.0
    solver.options['mip_abs_gap'] = 0.0
    if not len(model.levels):
        model.objective = pyo.Objective(expr=0, sense=pyo.minimize)
        _solve(solver, model)
        return [], list(cars)

    stages: list[Record] = []
    remaining = list(model.cars)
    model.precision_checks = pyo.ConstraintList()
    for level in model.levels:
        group = [g for g in goals if g['key'] in model.goals and g['priority'] == level]
        if level == model.levels.first():
            model.objective = pyo.Objective(expr=cost(model, group), sense=pyo.minimize)
        else:
            model.objective.set_value(cost(model, group))
        selected = _solve(solver, model)

        # Только после решения проверяем точные равенства для отчёта. HiGHS
        # работает с float и может счесть очень близкие значения одинаковыми.
        scores = {
            i: sum((contribution(cars[i]['values'][g['key']], g) for g in group), Fraction())
            for i in remaining
        }
        candidates = remaining
        while True:
            if selected in candidates:
                better = [i for i in candidates if scores[i] < scores[selected]]
                if not better:
                    break
                candidates = better
            # При потере точности уточняем множество и повторяем тот же этап.
            model.precision_checks.add(sum(model.x[i] for i in candidates) == 1)
            selected = _solve(solver, model)
            if selected not in candidates:
                raise OptimizationError('HiGHS нарушил ограничение выбора автомобиля')

        optimum = pyo.value(model.objective)
        # Не переносим погрешность допустимости HiGHS в точное равенство
        # следующего этапа. Восстанавливаем значение на выбранной машине.
        exact = scores[selected]
        if not isclose(optimum, float(exact), rel_tol=1e-13, abs_tol=0.0):
            optimum = float(exact)
        if level != model.levels.last():
            # Сохраняем текущее выражение до замены цели на следующем уровне.
            model.fixed_optima.add(model.objective.expr == optimum)
        survivors = [i for i in remaining if scores[i] == exact]
        stages.append(dict(priority=level, optimum=float(exact), exact=str(exact),
                           before=len(remaining), after=len(survivors),
                           survivors=[cars[i]['name'] for i in survivors]))
        remaining = survivors
    return stages, [cars[i] for i in remaining]
