from copy import deepcopy
import json
from pathlib import Path
import pytest
from app.demo import demo
from app.domain import solve, validate, ValidationError


def test_brand_and_selection_are_hard_filters():
    d=demo()
    d['cars']=d['cars'][:6]
    d['filters']['brand']='Kia'
    assert solve(d)['winners']==['Kia Ceed SW 1.6 AT']
    d['cars'][1]['selected']=False
    assert solve(d)['winners']==['Kia K5 2.0 AT']
    d['cars'][3]['selected']=False
    assert solve(d)['status']=='infeasible'


def test_search_body_and_transmission_filters():
    d=demo();d['cars']=d['cars'][:6];d['filters']['query']='OCTAVIA'
    assert solve(d)['winners']==['Skoda Octavia 1.4 AT']
    d=demo();d['cars']=d['cars'][:6];d['filters'].update(body='Седан',transmission='Автомат')
    assert solve(d)['winners']==['Hyundai Elantra 2.0 AT']
    d=demo();d['cars']=d['cars'][:6];d['filters']['transmission']='Робот'
    assert solve(d)['winners']==['Volkswagen Tiguan 1.4 DSG']


def test_zero_weights_still_apply_brand_filter():
    d=demo()
    d['cars']=d['cars'][:6]
    for g in d['goals']:g['weight']=0
    d['filters']['brand']='Kia'
    assert solve(d)['winners']==['Kia Ceed SW 1.6 AT','Kia K5 2.0 AT']


def test_all_unselected_is_explicitly_infeasible():
    d=demo()
    for c in d['cars']:c['selected']=False
    assert solve(d)['status']=='infeasible'


@pytest.mark.parametrize('field,value',[('body','Unknown'),('transmission','Unknown'),('image_key','../../secret'),('selected','true')])
def test_car_metadata_is_validated(field,value):
    d=demo();d['cars'][0][field]=value
    with pytest.raises(ValidationError):validate(d)


def test_age_and_reference_year_validation():
    d=demo();d['reference_year']=2026.5
    with pytest.raises(ValidationError):validate(d)
    d=demo();d['cars'][0]['values']['age']=3.5
    with pytest.raises(ValidationError):validate(d)


def test_filters_and_metadata_survive_roundtrip():
    d=demo();d['filters']['query']='Kia';d['cars'][0]['selected']=False
    saved=validate(d)
    assert saved['filters']['query']=='Kia'
    assert saved['cars'][0]['selected'] is False
    assert saved['cars'][1]['body']=='Универсал'
    assert solve(saved)==solve(d)


def test_old_supplier_payload_cannot_be_reinterpreted():
    d=demo();d['suppliers']=d.pop('cars')
    with pytest.raises(ValidationError):validate(d)


def test_full_catalog_has_100_distinct_selectable_offers():
    d=demo()
    assert len(d['cars'])==100
    assert len({c['name'] for c in d['cars']})==100
    assert len({c['brand'] for c in d['cars']})==25
    assert not any('лот ' in c['name'] for c in d['cars'])
    assert all(c['selected'] for c in d['cars'])
    assert len(validate(d)['cars'])==100
    result=solve(d)
    assert len(result['ranking'])==100


def test_each_catalog_model_has_a_local_photo_and_credit():
    root = Path(__file__).parents[1] / 'app' / 'static' / 'cars'
    catalog = demo()['cars']
    credits = json.loads((root / 'credits.json').read_text(encoding='utf-8'))
    by_key = {credit['key']: credit for credit in credits}
    assert len(by_key) == len(catalog) == 100
    for car in catalog:
        key = car['image_key']
        assert key in by_key
        assert (root / f'{key}.jpg').read_bytes().startswith(b'\xff\xd8\xff')
        assert by_key[key]['commons'].startswith('https://commons.wikimedia.org/wiki/File:')
        assert by_key[key]['LicenseShortName']
