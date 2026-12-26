"""Inventory actual nested FastAPI routes; authentication source is not test coverage."""
import inspect,json,os
from pathlib import Path


def routes(router):
    for route in router.routes:
        if hasattr(route,'original_router'):
            yield from routes(route.original_router)
        elif hasattr(route,'methods'):yield route


from security.principals import route_domain as family


def main():
    from gateway.main import app
    inventory=[]
    for route in routes(app):
        for method in sorted(route.methods):
            endpoint=route.endpoint
            try:source=inspect.getsourcefile(endpoint);line=inspect.getsourcelines(endpoint)[1]
            except(TypeError,OSError):source='framework';line=0
            group=family(route.path,method)
            inventory.append({'method':method,'path':route.path,'domain':group,
                'authentication':{'ops':'persistent d2c_ops cookie only','owner':'persistent d2c_owner cookie','owner-browser':'persistent d2c_owner cookie','staff':'owner cookie OR tenant supervisor bearer','customer':'opaque customer capability Session header or cookie','tenant-bearer-only':'widget or supervisor bearer only; no owner cookie','customer-or-tenant':'customer capability or trusted tenant entry','metrics-secret':'METRICS_TOKEN bearer'}.get(group,'public'),
                'tenant_derivation':'authenticated credential; ops may explicitly select authorized target'if group!='public'else'public widget path, never authenticated identity',
                'ownership':'tenant/resource predicates and PostgreSQL RLS; customer additionally customer_ref'if group!='public'else'none; request-only public forms',
                'business_state':'expiry/revocation/disabled/paused gates; operation-specific state transitions',
                'side_effect':method not in {'GET','HEAD','OPTIONS'},'denials':[401,403,404,409],
                'source':str(source)+':'+str(line),'regression_reference':'tests/api/test_phase3_security.py; existing route/resource suites; postgres-security.json',
                'coverage':'family and representative resource controls; exhaustive per-route positive/negative journey coverage NOT CLAIMED'})
    out=Path('docs/backend-release')
    (out/'phase3-route-inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
    schema=app.openapi();schemes={'ownerCookie':{'type':'apiKey','in':'cookie','name':'d2c_owner'},'opsCookie':{'type':'apiKey','in':'cookie','name':'d2c_ops'},'tenantBearer':{'type':'http','scheme':'bearer'},'customerCapability':{'type':'apiKey','in':'header','name':'Authorization','description':'Session <opaque capability>'}}
    schema.setdefault('components',{}).setdefault('securitySchemes',{}).update(schemes)
    for row in inventory:
        operation=schema.get('paths',{}).get(row['path'],{}).get(row['method'].lower())
        if not operation:continue
        group=row['domain'];operation['x-auth-domain']=group
        if group=='ops':operation['security']=[{'opsCookie':[]}]
        elif group in {'owner','owner-browser'}:operation['security']=[{'ownerCookie':[]}]
        elif group=='staff':operation['security']=[{'ownerCookie':[]},{'tenantBearer':[]}]
        elif group=='customer':operation['security']=[{'customerCapability':[]}]
        if row['side_effect']and group!='public':
            operation.setdefault('parameters',[]).append({'in':'header','name':'X-CSRF-Token','required':False,'schema':{'type':'string'},'description':'Required with production owner/ops cookies; session-bound proof from /v1/auth/session or /v1/ops/session.'})
    (out/'phase3-openapi.json').write_text(json.dumps(schema,indent=2,default=str)+'\n')
    return inventory


if __name__=='__main__':main()
