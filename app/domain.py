"""Pure domain: exact finite binary lexicographic goal programming.

x_j in {0,1}, sum(x_j)=1. Enumerating each car enumerates ALL feasible
decision vectors. Fractions prevent epsilon ties from changing priority order.
"""
from typing import Any
from fractions import Fraction
import math
from pathlib import Path

CRITERIA = [
    ('price', 'Цена', '₽', 0, 1000000000, 'le', 2500000, 1, 500000),
    ('age', 'Возраст', 'лет', 0, 100, 'le', 5, 1, 5),
    ('mileage', 'Пробег', 'км', 0, 5000000, 'le', 70000, 2, 70000),
    ('fuel', 'Расход топлива', 'л/100 км', 0, 100, 'le', 8, 2, 8),
    ('power', 'Мощность', 'л. с.', 0, 2000, 'ge', 150, 3, 150),
    ('trunk', 'Объём багажника', 'л', 0, 5000, 'ge', 450, 3, 450),
    ('clearance', 'Клиренс', 'мм', 0, 600, 'ge', 150, 4, 150),
    ('acceleration', 'Разгон до 100 км/ч', 'с', 0, 120, 'le', 10, 4, 10),
]
BODY_TYPES = ('Седан', 'Лифтбек', 'Хетчбэк', 'Универсал', 'Внедорожник', 'Купе', 'Минивэн')
TRANSMISSIONS = ('Автомат', 'Робот', 'Механика', 'Вариатор')
IMAGE_KEYS = tuple(p.stem for p in (Path(__file__).parent / 'static' / 'cars').glob('*.jpg')) + ('',)



class ValidationError(ValueError):
    pass


def number(value: Any, label: str, low: float, high: float) -> int | float:
    """Проверяет числовое значение и допустимый диапазон."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f'{label}: требуется число')
    if not math.isfinite(value) or not low <= value <= high:
        raise ValidationError(f'{label}: допустимо от {low} до {high}')
    return value


def text(value: Any, label: str, limit: int = 120) -> str:
    """Проверяет непустое текстовое поле и удаляет крайние пробелы."""
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValidationError(f'{label}: введите от 1 до {limit} символов')
    return value.strip()


def validate(data: Any) -> dict[str, Any]:
    """Проверяет сценарий и возвращает нормализованные исходные данные."""
    if not isinstance(data, dict):
        raise ValidationError('Ожидается объект сценария')
    title = text(data.get('title'), 'Название')
    goals, cars = data.get('goals'), data.get('cars')
    if not isinstance(goals, list) or len(goals) != 8:
        raise ValidationError('Требуется ровно 8 целей')
    if not isinstance(cars, list) or not 1 <= len(cars) <= 200:
        raise ValidationError('Требуется от 1 до 200 автомобилей')
    reference_year = number(data.get('reference_year', 2026), 'Год сценария', 1900, 2100)
    if int(reference_year) != reference_year:
        raise ValidationError('Год сценария должен быть целым')
    filters = data.get('filters', {})
    if not isinstance(filters, dict):
        raise ValidationError('Некорректные фильтры')
    clean_filters = {}
    for key in ('brand', 'body', 'transmission', 'query'):
        value = filters.get(key, '')
        if not isinstance(value, str) or len(value) > 40:
            raise ValidationError('Некорректный фильтр')
        clean_filters[key] = value.strip()
    clean_goals = []
    for spec, g in zip(CRITERIA, goals):
        key, label, _, low, high, *_ = spec
        if not isinstance(g, dict) or g.get('key') != key:
            raise ValidationError('Нарушен состав или порядок критериев')
        direction = g.get('direction')
        if direction not in ('le', 'ge', 'eq'):
            raise ValidationError('Направление цели должно быть le, ge или eq')
        priority = number(g.get('priority'), 'Приоритет', 1, 5)
        if int(priority) != priority:
            raise ValidationError('Приоритет должен быть целым')
        hard = g.get('hard', False)
        if not isinstance(hard, bool):
            raise ValidationError('Признак жёсткого ограничения должен быть логическим')
        clean_goals.append(dict(key=key, direction=direction,
            target=number(g.get('target'), label, low, high),
            priority=int(priority), weight=number(g.get('weight'), 'Вес', 0, 1000),
            scale=number(g.get('scale'), 'Масштаб', 0.000001, 1000000000), hard=hard))
    clean_cars = []
    names = set()
    for s in cars:
        if not isinstance(s, dict) or not isinstance(s.get('values'), dict):
            raise ValidationError('Некорректная запись автомобиля')
        name = text(s.get('name'), 'Имя автомобиля')
        if name.casefold() in names:
            raise ValidationError('Названия автомобилей должны быть уникальны')
        names.add(name.casefold())
        values = {k: number(s['values'].get(k), label, lo, hi)
                  for k, label, _, lo, hi, *_ in CRITERIA}
        if int(values['age']) != values['age'] or values['age'] > reference_year - 1886:
            raise ValidationError('Возраст автомобиля должен быть целым и соответствовать году сценария')
        brand = text(s.get('brand', name.split()[0]), 'Марка', 40)
        body, transmission = s.get('body', 'Седан'), s.get('transmission', 'Автомат')
        if body not in BODY_TYPES or transmission not in TRANSMISSIONS:
            raise ValidationError('Неизвестный кузов или коробка передач')
        image_key = s.get('image_key', '')
        if image_key not in IMAGE_KEYS:
            raise ValidationError('Неизвестная фотография модели')
        selected = s.get('selected', True)
        if not isinstance(selected, bool):
            raise ValidationError('Признак выбора должен быть логическим')
        clean_cars.append(dict(name=name, values=values, brand=brand, body=body,
                              transmission=transmission, image_key=image_key, selected=selected))
    return dict(title=title, reference_year=int(reference_year), filters=clean_filters, goals=clean_goals, cars=clean_cars)


def F(value: int | float) -> Fraction:
    """Представляет число точной дробью для сравнения без ошибок округления."""
    return Fraction(str(value))


def deviations(value: int | float, goal: dict[str, Any]) -> tuple[Fraction, Fraction, Fraction]:
    """Вычисляет отрицательное и положительное отклонения и взвешенный штраф."""
    """f(x) + d_minus - d_plus = target; penalize only unwanted side."""
    delta = F(value) - F(goal['target'])
    minus, plus = max(-delta, 0), max(delta, 0)
    penalty = plus if goal['direction'] == 'le' else minus if goal['direction'] == 'ge' else minus + plus
    return minus, plus, penalty


def solve(data: dict[str, Any]) -> dict[str, Any]:
    """Сравнивает допустимые автомобили по приоритетам целей слева направо."""
    data = validate(data)
    goals = data['goals']
    active = [g for g in goals if not g['hard'] and g['weight'] > 0]
    levels = sorted({g['priority'] for g in active})
    rows, excluded = [], []
    for car in data['cars']:
        details, reasons = [], []
        if not car['selected']:
            reasons.append('Не выбран для сравнения')
        for field, value in data['filters'].items():
            if field == 'query':
                if value and value.casefold() not in car['name'].casefold():
                    reasons.append('Поисковый запрос')
                continue
            if value and car[field] != value:
                reasons.append({'brand':'Фильтр марки', 'body':'Фильтр кузова', 'transmission':'Фильтр коробки'}[field])
        vector = {p: Fraction(0) for p in levels}
        for g in goals:
            minus, plus, penalty = deviations(car['values'][g['key']], g)
            contribution = penalty * F(g['weight']) / F(g['scale']) if not g['hard'] else Fraction(0)
            details.append(dict(key=g['key'], value=car['values'][g['key']],
                target=g['target'], minus=float(minus), plus=float(plus),
                penalty=float(penalty), contribution=float(contribution),
                hard=g['hard'], weight=g['weight'], priority=g['priority']))
            if g['hard'] and penalty > 0:
                reasons.append(g['key'])
            if not g['hard'] and g['weight'] > 0:
                vector[g['priority']] += contribution
        if reasons:
            excluded.append(dict(name=car['name'], reasons=reasons))
        else:
            rows.append(dict(name=car['name'], details=details,
                             exact=tuple(vector[p] for p in levels)))
    if not rows:
        return dict(status='infeasible', winners=[], ranking=[], stages=[],
                    excluded=excluded, levels=levels,
                    message='Нет автомобилей, соответствующих выбору, фильтрам и жёстким ограничениям. Измените условия или данные.')
    # Each stage freezes the exact optimum of all previous levels by keeping
    # only their minimizers. This is equivalent to sequential constrained solves.
    remaining = list(rows)
    stages = []
    for i, p in enumerate(levels):
        optimum = min(r['exact'][i] for r in remaining)
        before = len(remaining)
        remaining = [r for r in remaining if r['exact'][i] == optimum]
        stages.append(dict(priority=p, optimum=float(optimum), exact=str(optimum),
            before=before, after=len(remaining), survivors=[r['name'] for r in remaining]))
    rows.sort(key=lambda r: r['exact'])
    rank, previous = 0, None
    for i, r in enumerate(rows):
        if r['exact'] != previous:
            rank = i + 1
        previous = r['exact']
        r['rank'] = rank
        r['vector'] = [float(v) for v in r['exact']]
        del r['exact']
    return dict(status='optimal' if active else 'indifferent',
        winners=[r['name'] for r in remaining], ranking=rows, stages=stages,
        excluded=excluded, levels=levels,
        message='Все мягкие цели отключены: допустимые автомобили равноценны.' if not active else
        'Меньше отклонение — лучше. Первый различающийся уровень определяет предпочтение.')
