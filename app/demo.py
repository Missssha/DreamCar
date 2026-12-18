from typing import Any
from .domain import CRITERIA
from pathlib import Path
import re


# One entry per model. The short codes identify the body style.
# All numeric measurements remain fictional educational examples.
MODEL_GROUPS = (
    ('Skoda', 'Octavia:li, Superb:li, Rapid:li, Karoq:su'),
    ('Kia', 'Ceed SW:wa, K5:se, Rio:se, Sportage:su'),
    ('Hyundai', 'Elantra:se, Solaris:se, Sonata:se, Tucson:su'),
    ('Toyota', 'Camry:se, Corolla:se, RAV4:su, Highlander:su'),
    ('Volkswagen', 'Tiguan:su, Polo:se, Passat:se, Touareg:su'),
    ('Honda', 'Civic:se, Accord:se, CR-V:su, HR-V:su'),
    ('Mazda', '3:se, 6:se, CX-5:su, CX-9:su'),
    ('Nissan', 'Almera:se, Qashqai:su, X-Trail:su, Teana:se'),
    ('Renault', 'Logan:se, Duster:su, Arkana:su, Kaptur:su'),
    ('Ford', 'Focus:ha, Mondeo:se, Kuga:su, Explorer:su'),
    ('BMW', '3 Series:se, 5 Series:se, X3:su, X5:su'),
    ('Mercedes-Benz', 'C-Class:se, E-Class:se, GLC:su, GLE:su'),
    ('Audi', 'A3:se, A4:se, Q3:su, Q5:su'),
    ('Volvo', 'S60:se, S90:se, XC60:su, XC90:su'),
    ('Peugeot', '308:ha, 408:se, 3008:su, 5008:su'),
    ('Subaru', 'Impreza:se, Legacy:se, Forester:su, Outback:wa'),
    ('Mitsubishi', 'Lancer:se, ASX:su, Outlander:su, Pajero Sport:su'),
    ('Lada', 'Granta:se, Vesta:se, Niva Travel:su, XRAY:ha'),
    ('Geely', 'Coolray:su, Atlas:su, Monjaro:su, Emgrand:se'),
    ('Chery', 'Tiggo 4 Pro:su, Tiggo 7 Pro:su, Tiggo 8 Pro:su, Arrizo 8:se'),
    ('Haval', 'Jolion:su, F7:su, Dargo:su, H9:su'),
    ('Opel', 'Astra:ha, Insignia:se, Mokka:su, Grandland:su'),
    ('Suzuki', 'Swift:ha, Vitara:su, SX4:su, Jimny:su'),
    ('Citroen', 'C4:ha, C5 Aircross:su, Berlingo:mi, C-Elysee:se'),
    ('Jeep', 'Compass:su, Renegade:su, Cherokee:su, Grand Cherokee:su'),
)
BODY = {'se': 'Седан', 'li': 'Лифтбек', 'ha': 'Хетчбэк',
        'wa': 'Универсал', 'su': 'Внедорожник', 'mi': 'Минивэн'}


def demo() -> dict[str, Any]:
    """Создаёт исходный каталог и стандартные цели для первого запуска."""
    # Synthetic offers and measurements, not live listings or verified specs.
    data = [
        ('Skoda Octavia 1.4 AT', 'Skoda', 'Лифтбек', 'Автомат', 'octavia', [2450000, 5, 65000, 6.5, 150, 578, 155, 8.5]),
        ('Kia Ceed SW 1.6 AT', 'Kia', 'Универсал', 'Автомат', 'ceed', [2150000, 4, 55000, 7.2, 150, 625, 145, 9.8]),
        ('Hyundai Elantra 2.0 AT', 'Hyundai', 'Седан', 'Автомат', 'elantra', [2350000, 4, 48000, 7.4, 150, 402, 150, 9.9]),
        ('Kia K5 2.0 AT', 'Kia', 'Седан', 'Автомат', 'k5', [2490000, 5, 80000, 8.5, 150, 510, 155, 10.6]),
        ('Toyota Camry 2.5 AT', 'Toyota', 'Седан', 'Автомат', 'camry', [2800000, 5, 62000, 7.8, 181, 493, 160, 9.9]),
        ('Volkswagen Tiguan 1.4 DSG', 'Volkswagen', 'Внедорожник', 'Робот', 'tiguan', [2400000, 7, 95000, 7.5, 150, 615, 200, 9.2]),
    ]
    photographed = {('Skoda', 'Octavia'), ('Kia', 'Ceed SW'), ('Hyundai', 'Elantra'),
                   ('Kia', 'K5'), ('Toyota', 'Camry'), ('Volkswagen', 'Tiguan')}
    index = 0
    for brand, group in MODEL_GROUPS:
        for item in group.split(', '):
            model, body_code = item.rsplit(':', 1)
            if (brand, model) in photographed:
                continue
            body = BODY[body_code]
            age = 2 + (index * 7) % 11
            mileage = age * (8000 + (index * 719) % 7000) + 3000
            premium = brand in {'BMW', 'Mercedes-Benz', 'Audi', 'Volvo', 'Jeep'}
            base_price = 2050000 + (900000 if premium else 0) + (400000 if body_code == 'su' else 0)
            price = max(650000, base_price + (index % 7) * 95000 - age * 85000)
            power = (180 if premium else 110) + (25 if body_code == 'su' else 0) + (index % 4) * 10
            trunk = {'se': 450, 'li': 520, 'ha': 360, 'wa': 560, 'su': 510, 'mi': 600}[body_code] + (index % 5) * 12
            clearance = {'se': 150, 'li': 150, 'ha': 145, 'wa': 155, 'su': 190, 'mi': 170}[body_code] + (index % 4) * 5
            fuel = round(6.2 + (0.9 if body_code == 'su' else 0) + (index % 7) * .2, 1)
            acceleration = round(max(6.5, 12.5 - power / 45 + (index % 4) * .3), 1)
            gear = ('Автомат', 'Робот', 'Механика', 'Вариатор')[index % 4]
            values = [price, age, mileage, fuel, power, trunk, clearance, acceleration]
            name = f'{brand} {model}'
            image_key = re.sub('[^a-z0-9]+', '-', name.lower()).strip('-')
            if not (Path(__file__).parent / 'static' / 'cars' / f'{image_key}.jpg').is_file():
                image_key = ''
            data.append((name, brand, body, gear, image_key, values))
            index += 1
    return dict(title='Автомобиль для города и путешествий', reference_year=2026,
        filters=dict(brand='', body='', transmission=''),
        goals=[dict(key=k, direction=d, target=t, priority=p, weight=1,
                    scale=s, hard=False) for k, _, _, _, _, d, t, p, s in CRITERIA],
        cars=[dict(name=n, brand=b, body=body, transmission=gear, image_key=image,
                   selected=True, values=dict(zip([c[0] for c in CRITERIA], values)))
              for n,b,body,gear,image,values in data])
