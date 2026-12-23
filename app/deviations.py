"""Точная проверка решений и детализация рейтинга для интерфейса."""
from fractions import Fraction
from typing import Any


def F(value: int | float) -> Fraction:
    """Представляет число точной дробью для сравнения без ошибок округления."""
    return Fraction(str(value))


def deviations(value: int | float, goal: dict[str, Any]) -> tuple[Fraction, Fraction, Fraction]:
    """Вычисляет отрицательное и положительное отклонения и нежелательное отклонение."""
    delta = F(value) - F(goal['target'])
    minus, plus = max(-delta, 0), max(delta, 0)
    penalty = plus if goal['direction'] == 'le' else minus if goal['direction'] == 'ge' else minus + plus
    return minus, plus, penalty


def contribution(value: int | float, goal: dict[str, Any]) -> Fraction:
    """Вклад одного критерия в отчёт, рассчитанный без округления."""
    if goal['hard'] or not goal['weight']:
        return Fraction()
    return deviations(value, goal)[2] * F(goal['weight']) / F(goal['scale'])
