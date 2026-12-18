from copy import deepcopy
from fractions import Fraction
import pytest
from app.domain import solve, validate, deviations, ValidationError
from app.demo import demo


def test_demo_stages_and_ties():
    d = demo()
    d['cars'] = d['cars'][:6]
    r = solve(d)
    assert r['status'] == 'optimal'
    assert r['winners'] == ['Skoda Octavia 1.4 AT']
    assert [s['after'] for s in r['stages']] == [4, 3, 2, 1]
    assert r['ranking'][0]['vector'] == [0, 0, 0, 0]


def test_zero_weights_are_all_equal():
    d = demo()
    for g in d['goals']:
        g['weight'] = 0
    r = solve(d)
    assert r['status'] == 'indifferent'
    assert len(r['winners']) == 100
    assert all(x['rank'] == 1 for x in r['ranking'])


def test_zero_single_weight_changes_outcome():
    d = demo()
    d['cars'] = d['cars'][:6]
    d['goals'][6]['weight'] = 0
    assert solve(d)['winners'] == ['Skoda Octavia 1.4 AT', 'Kia Ceed SW 1.6 AT']


def test_lower_priority_cannot_compensate_higher():
    d = demo()
    for g in d['goals']:
        g['weight'] = 0
    d['goals'][0].update(weight=1, priority=1, target=0, scale=1)
    d['goals'][1].update(weight=1000, priority=2, target=0, scale=.000001)
    d['cars'] = [dict(name='A', values={**d['cars'][0]['values'], 'price':1, 'age':100}),
                      dict(name='B', values={**d['cars'][0]['values'], 'price':2, 'age':0})]
    assert solve(d)['winners'] == ['A']
    d['goals'][0]['priority'] = 2
    assert solve(d)['winners'] == ['B']


def test_hard_constraints_ignore_zero_weight():
    d = demo()
    d['cars'] = d['cars'][:6]
    for g in d['goals']:
        g['weight'] = 0
    d['goals'][0].update(hard=True, target=2200000)
    assert solve(d)['winners'] == ['Kia Ceed SW 1.6 AT']
    d['goals'][0]['target'] = 1
    r = solve(d)
    assert r['status'] == 'infeasible' and len(r['excluded']) == 6


def test_unattainable_soft_target_is_not_infeasible():
    d = demo()
    d['goals'][0]['target'] = 1
    assert solve(d)['status'] == 'optimal'


@pytest.mark.parametrize('direction,expected', [('le',3), ('ge',0), ('eq',3)])
def test_deviation_equation(direction, expected):
    g = dict(direction=direction, target=7)
    minus, plus, penalty = deviations(10, g)
    assert 10 + minus - plus == 7
    assert penalty == expected


@pytest.mark.parametrize('field,value', [('scale',0), ('weight',-1), ('target',float('nan')), ('priority',1.5), ('priority',True), ('hard','yes'), ('weight',float('inf'))])
def test_invalid_goals(field,value):
    d = demo()
    d['goals'][0][field] = value
    with pytest.raises(ValidationError):
        validate(d)


def test_duplicate_and_empty_cars():
    d = demo()
    d['cars'].append(deepcopy(d['cars'][0]))
    with pytest.raises(ValidationError):
        validate(d)
    d['cars'] = []
    with pytest.raises(ValidationError):
        validate(d)


def test_fraction_equality_no_float_accumulation():
    assert deviations(.3, dict(target=.1,direction='le'))[2] == Fraction(1,5)


def test_book_example_regression():
    # Papathanasiou & Ploskas §6.4: enumerate all feasible integer decisions.
    feasible = [(x,y) for x in range(60,141) for y in range(60,141) if x+y<=200]
    h = lambda x,y: (max(2*x+2*y-380,0), max(18000-100*x-90*y,0),
                     max(2*x+4*y-600,0)+max(5*x+3*y-700,0))
    winner = min(feasible, key=lambda xy:h(*xy))
    assert winner == (90,100)
    assert h(*winner) == (0,0,50)
