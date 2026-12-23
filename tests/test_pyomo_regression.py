"""Проверки эквивалентности Pyomo и прежнего точного расчёта."""
from copy import deepcopy
import pytest
import pyomo.environ as pyo
from app import pyomo_optimizer
import importlib.util
from pathlib import Path
import random

from app import domain
from app.demo import demo
from app.pyomo_optimizer import optimize

spec = importlib.util.spec_from_file_location('legacy_domain', Path(__file__).with_name('legacy_domain.py'))
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
legacy.IMAGE_KEYS = domain.IMAGE_KEYS


def test_pyomo_preserves_extremely_close_exact_priorities():
    cars = [
        dict(name=name, values=dict(fuel=fuel, age=age))
        for name, fuel, age in [('Почти минимум', 1e-30, 0), ('Точный минимум', 0, 2), ('Далёкий', 1, 0)]
    ]
    goals = [dict(key=key, target=0, direction='le', scale=1, weight=1, hard=False, priority=k)
             for k, key in enumerate(['fuel', 'age'], 1)]
    stages, winners = optimize(cars, goals)
    assert [row['name'] for row in winners] == ['Точный минимум']
    assert stages[0]['exact'] == '0'
    assert stages[0]['survivors'] == ['Точный минимум']


def test_pyomo_matches_previous_calculator_across_scenarios():
    base = demo()
    for seed in range(20):
        rng = random.Random(seed)
        scenario = deepcopy(base)
        scenario['cars'] = scenario['cars'][:15]
        for goal in scenario['goals']:
            goal['weight'] = rng.choice([0, 0.1, 1, 2, 10])
            goal['priority'] = rng.randint(1, 5)
            goal['direction'] = rng.choice(['le', 'ge', 'eq'])
            goal['hard'] = rng.random() < 0.08
        for car in scenario['cars']:
            car['selected'] = rng.random() > 0.1
        expected = legacy.solve(scenario)
        actual = domain.solve(scenario)
        assert actual == expected, f'Сценарий {seed}'

def test_site_actually_invokes_pyomo_optimizer(monkeypatch):
    seen = []
    original = domain.optimize
    def monitored(rows, goals):
        seen.append((len(rows), sorted({g["priority"] for g in goals})))
        return original(rows, goals)
    monkeypatch.setattr(domain, 'optimize', monitored)
    scenario = demo()
    result = domain.solve(scenario)
    assert seen == [(100, [1, 2, 3, 4])]
    assert result['winners'] == ['Skoda Octavia 1.4 AT', 'Skoda Karoq', 'Chery Tiggo 7 Pro']


def test_explicit_deviations_and_priority_locks(monkeypatch):
    data = demo()
    data['goals'][0].update(target=0, weight=3)
    models = []
    original = pyomo_optimizer._solve

    def inspect(solver, model):
        selected = original(solver, model)
        assert len(list(model.component_data_objects(pyo.Objective, active=True))) == 1
        assert not list(model.component_objects(pyo.Expression))
        first = model.fixed_optima[1].body if len(model.fixed_optima) else model.objective.expr
        models.append((len(model.fixed_optima), pyo.value(first)))
        assert model.x[selected].is_binary()
        assert model.d_minus['price'].is_continuous()
        assert len(model.balance) == 8
        assert pyo.value(model.d_plus['price']) == pytest.approx(data['cars'][selected]['values']['price'])
        return selected

    monkeypatch.setattr(pyomo_optimizer, '_solve', inspect)
    result = domain.solve(data)
    assert [count for count, _ in models] == [0, 1, 2, 3]
    assert all(abs(cost - result['stages'][0]['optimum']) < 1e-7 for _, cost in models)


def test_hard_limits_and_disabled_goals():
    data = demo()
    data['goals'][0].update(hard=True, weight=0)
    data['goals'][1]['weight'] = 0
    m = pyomo_optimizer.build_model(data['cars'], data['goals'])
    assert len(m.hard_limits) == 1
    assert len(m.balance) == 6
    assert list(m.levels) == [2, 3, 4]
