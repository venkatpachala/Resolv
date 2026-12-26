"""Anonymous requests cannot reach private route families before DTO validation."""
import re
import pytest
from fastapi.testclient import TestClient
from gateway.main import app
from evaluation.inventory_phase3_routes import routes,family


@pytest.mark.parametrize('method,path',[(method,route.path)for route in routes(app)for method in route.methods if family(route.path,method)in {'owner','owner-browser','staff','customer','ops'}])
def test_private_route_anonymous_denial(method,path,monkeypatch):
    monkeypatch.setenv('ALLOW_LEGACY_ACTOR_HEADERS','0')
    target=re.sub(r'\{[^}]+\}','unavailable-resource',path)
    result=TestClient(app).request(method,target,json={}if method!='GET'else None,follow_redirects=False)
    assert result.status_code in {401,403,303},(method,path,result.status_code)
