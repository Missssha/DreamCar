import pytest
from fastapi.testclient import TestClient
from app import create_app
from app.demo import demo


@pytest.fixture
def app(tmp_path):
    return create_app(dict(TESTING=True, SECRET_KEY='test-only', DATABASE=str(tmp_path/'test.sqlite3')))


def register(client,name='student'):
    token = client.get('/api/bootstrap').json()['csrf']
    r = client.post('/api/auth/register',json=dict(username=name,password='password123'),headers={'X-CSRF-Token':token})
    assert r.status_code == 200
    return {'X-CSRF-Token':r.json()['csrf']}


def test_real_weights_and_history(app):
    c = TestClient(app)
    h = register(c)
    payload = demo()
    payload['cars'] = payload['cars'][:6]
    r = c.post('/api/calculate',json={'scenario':payload},headers=h)
    assert r.json()['winners'] == ['Skoda Octavia 1.4 AT']
    payload['goals'][6]['weight'] = 0
    r = c.post('/api/calculate',json={'scenario':payload},headers=h)
    assert len(r.json()['winners']) == 2
    history = c.get('/api/runs').json()
    assert len(history) == 2
    snapshot = c.get(f"/api/runs/{history[0]['id']}").json()
    assert snapshot['scenario']['goals'][6]['weight'] == 0
    csv = c.get(f"/api/runs/{history[0]['id']}?format=csv")
    assert csv.status_code == 200 and csv.content.startswith(b'\xef\xbb\xbf')


def test_scenario_crud_isolation_and_events(app):
    a,b = TestClient(app), TestClient(app)
    ha,hb = register(a,'alice'),register(b,'bob')
    saved = a.post('/api/scenarios',json=demo(),headers=ha).json()['id']
    run = a.post('/api/calculate',json=dict(scenario=demo(),scenario_id=saved),headers=ha).json()['run_id']
    assert b.get('/api/scenarios').json() == []
    for method in ('get','put','delete'):
        response = getattr(b,method)(f'/api/scenarios/{saved}',headers=hb,**({'json':demo()} if method=='put' else {}))
        assert response.status_code == 404
    assert b.get(f'/api/runs/{run}').status_code == 404
    assert b.post('/api/calculate',json=dict(scenario=demo(),scenario_id=saved),headers=hb).status_code == 404
    data = demo(); data['title'] = 'Обновлённый'
    assert a.put(f'/api/scenarios/{saved}',json=data,headers=ha).status_code == 200
    assert a.get(f'/api/scenarios/{saved}').json()['data']['title'] == 'Обновлённый'
    assert a.delete(f'/api/scenarios/{saved}',headers=ha).status_code == 200
    assert a.get(f'/api/runs/{run}').status_code == 200
    with app.state.repository.transaction() as db:
        assert db.execute('SELECT count(*) FROM events').fetchone()[0] == 3


def test_csrf_auth_and_validation(app):
    c = TestClient(app)
    assert c.post('/api/scenarios',json=demo()).status_code == 403
    token = c.get('/api/bootstrap').json()['csrf']
    assert c.post('/api/calculate',json={},headers={'X-CSRF-Token':token}).status_code == 401
    h = register(c)
    bad = demo(); bad['goals'][0]['scale']=0
    assert c.post('/api/calculate',json=dict(scenario=bad),headers=h).status_code == 400
    assert c.post('/api/calculate',json=[],headers=h).status_code == 400
    assert c.post('/api/calculate',content='{',headers={**h, 'Content-Type':'application/json'}).status_code == 400
    assert c.get('/').status_code == 200
    assert c.get('/').headers['Content-Security-Policy']
    out = c.post('/api/auth/logout',json={},headers=h)
    assert c.get('/api/runs').status_code == 401
    assert c.post('/api/auth/login',json=dict(username='student',password='wrong1234'),headers={'X-CSRF-Token':out.json()['csrf']}).status_code == 401
    assert c.post('/api/auth/login',json=dict(username='student',password='password123'),headers={'X-CSRF-Token':out.json()['csrf']}).status_code == 200

def test_admin_catalog_and_users_permissions(app):
    guest = TestClient(app)
    assert guest.get('/api/admin/users').status_code == 401
    user = TestClient(app)
    user_headers = register(user, 'regular')
    assert user.get('/api/admin/users').status_code == 403
    assert user.put('/api/admin/catalog', json={'cars': demo()['cars']}, headers=user_headers).status_code == 403
    admin = TestClient(app)
    token = admin.get('/api/bootstrap').json()['csrf']
    response = admin.post('/api/auth/login', json={'username':'admin', 'password':'admin'}, headers={'X-CSRF-Token':token})
    assert response.status_code == 200 and response.json()['is_admin'] is True
    headers = {'X-CSRF-Token':response.json()['csrf']}
    assert {'admin','anna_demo','regular'} <= {u['username'] for u in admin.get('/api/admin/users').json()}
    cars = admin.get('/api/bootstrap').json()['demo']['cars']
    cars[0]['values']['price'] = 1234567
    assert admin.put('/api/admin/catalog', json={'cars':cars}, headers=headers).status_code == 200
    assert user.get('/api/bootstrap').json()['demo']['cars'][0]['values']['price'] == 1234567
    assert admin.put('/api/admin/catalog', json={'cars':[]}, headers=headers).status_code == 400



def test_removed_ai_endpoint_is_not_registered(app):
    client = TestClient(app)
    register(client, 'no_ai')
    assert client.get('/api/ai/chat').status_code == 404
