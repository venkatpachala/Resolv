"""Session-bound CSRF for console cookies; bearer capabilities use separate CORS."""
import os,secrets,hmac,hashlib
from urllib.parse import urlsplit
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.responses import JSONResponse


def origins():
    values={os.getenv('PUBLIC_APP_URL','').rstrip('/')}
    values.update(v.strip().rstrip('/')for v in os.getenv('TRUSTED_BROWSER_ORIGINS','').split(',')if v.strip())
    result=set()
    for value in values-{''}:
        parsed=urlsplit(value)
        if parsed.scheme in {'http','https'} and parsed.hostname and not parsed.username and not parsed.password:
            result.add(parsed.scheme+'://'+parsed.netloc)
    return result


def csrf(token):
    # Use the established application secret and standard HMAC, bound to opaque session.
    return hmac.new(os.getenv('OPS_SESSION_SECRET','').encode(),token.encode(),hashlib.sha256).hexdigest()


# Browser entry points must reject foreign Origins before parsing credentials.
AUTH_ENTRY = {"/login", "/signup", "/v1/ops/login", "/v1/auth/forgot-password", "/v1/auth/reset-password",
              "/v1/auth/verify-email", "/v1/auth/resend-verification"}
OWNER_BROWSER_WRITES = (AUTH_ENTRY - {"/v1/ops/login"}) | {"/logout", "/v1/auth/password", "/app/brand"}


def knowledge_form_part_limit(content_type):
    """Maximum encoded field size for a 100000-codepoint policy body."""
    return 4 * 100000 if content_type == "multipart/form-data" else 12 * 100000 + 128


def shopper_endpoint(path):
    return (
        path.startswith("/w/")
        or (path.startswith("/v1/customer/") and not path.startswith("/v1/customer/evidence/"))
        or path in {"/widget.js", "/v1/chat", "/chat", "/chat/stream", "/v1/sessions"}
    )


class BrowserSecurity(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        from controlplane.settings import production
        token=request.cookies.get('d2c_ops' if request.url.path.startswith('/v1/ops/') else 'd2c_owner')
        bearer=request.headers.get('authorization','').lower().startswith(('bearer ','session ')) and not request.url.path.startswith(('/app/','/v1/ops/','/v1/auth/')) and request.url.path not in OWNER_BROWSER_WRITES
        origin=request.headers.get('origin')
        mutating=request.method not in {'GET','HEAD','OPTIONS'}
        path = request.url.path
        fetch_site = request.headers.get('sec-fetch-site')
        if mutating and path in AUTH_ENTRY and (
                fetch_site == 'cross-site' or (origin and origin not in origins()
                and (production() or origin != str(request.base_url).rstrip('/')))):
            return JSONResponse({'detail': 'Untrusted origin'}, status_code=403)
        registration_write = path in {"/v1/auth/verify-email", "/v1/auth/resend-verification"}
        if mutating and token and not bearer and not registration_write:
            proof=request.headers.get('x-csrf-token','')
            valid_origin=origin in origins() or (not production() and origin in {None,str(request.base_url).rstrip('/')})
            # Native server-rendered forms cannot set a custom header. Accept
            # the same session-bound proof in a hidden field, only after origin
            # validation and with a bounded body. JSON APIs still require headers.
            content_type=request.headers.get('content-type','').split(';',1)[0]
            length=request.headers.get('content-length','')
            form_limit=8*1024*1024+65536
            if (not proof and valid_origin and request.method=='POST'
                    and content_type in {'application/x-www-form-urlencoded','multipart/form-data'}
                    and length.isdigit() and 0<int(length)<=form_limit):
                body=await request.body()  # BaseHTTPMiddleware replays this to the route.
                if len(body)<=form_limit:
                    options = {"max_files": 1, "max_fields": 20, "max_part_size": knowledge_form_part_limit(content_type)} if path.startswith("/app/knowledge/") else {}
                    async with request.form(**options) as form:
                        proof=str(form.get('_csrf',''))
            # Development browser compatibility still rejects explicit cross-origin requests.
            browser_write = path in OWNER_BROWSER_WRITES or path == "/v1/desk/settings"
            proof_required = production() or (path == "/app/brand" or path.startswith("/app/knowledge/")) or (browser_write and bool(origin or fetch_site))
            if not valid_origin or (proof_required and not hmac.compare_digest(proof.encode(), csrf(token).encode())):
                return JSONResponse({'detail':'CSRF validation failed','error':{'code':'CSRF_FAILED','message':'CSRF validation failed','retryable':False}},status_code=403)
        shopper=request.cookies.get('d2c_session')
        widget_origins={v.strip().rstrip('/') for v in os.getenv('TRUSTED_WIDGET_ORIGINS','').split(',') if v.strip()}
        if mutating and shopper_endpoint(path) and shopper and not token and not bearer and production():
            if origin not in origins()|widget_origins or request.headers.get('x-resolv-widget')!='1':
                return JSONResponse({'detail':'Shopper origin/proof required'},status_code=403)
        response=await call_next(request)
        # Set readable proof whenever a new session cookie is issued. HttpOnly session
        # itself never becomes readable. Host-only, Secure in production, Lax for console.
        for header in response.headers.getlist('set-cookie'):
            if header.startswith(('d2c_owner=','d2c_ops=')):
                value=header.split(';',1)[0].split('=',1)[1].strip('"')
                if value:response.set_cookie('d2c_csrf',csrf(value),httponly=False,secure=production(),samesite='lax',path='/')
        response.headers.setdefault('Referrer-Policy','no-referrer')
        response.headers['X-Content-Type-Options']='nosniff'
        return response


class ScopedCORS:
    """Storefront CORS never grants access to merchant/ops cookie APIs."""
    def __init__(self,app,**kwargs):self.app=app
    async def __call__(self,scope,receive,send):
        from starlette.middleware.cors import CORSMiddleware
        from http.cookies import SimpleCookie
        if scope['type']!='http':return await self.app(scope,receive,send)
        headers=dict(scope.get('headers',[]));origin=headers.get(b'origin',b'').decode()
        path=scope.get('path','')
        shopper=shopper_endpoint(path)
        widgets={s.strip().rstrip('/')for s in os.getenv('TRUSTED_WIDGET_ORIGINS','').split(',')if s.strip()}
        browser=origins()
        from controlplane.settings import production
        if not production():browser|={'http://127.0.0.1:8080','http://localhost:8080'}
        allowed=widgets if shopper and origin in widgets else browser
        if '*'in allowed:allowed=set()
        if shopper and origin in widgets:
            scope=dict(scope)
            cookies=SimpleCookie();cookies.load(headers.get(b'cookie',b'').decode())
            for key in ('d2c_owner','d2c_ops','d2c_csrf'):
                if key in cookies:del cookies[key]
            scope['headers']=[(k,v)for k,v in scope['headers']if k!=b'cookie']+[(b'cookie',cookies.output(header='',sep=';').strip().encode())]
        wrapped=CORSMiddleware(self.app,allow_origins=sorted(allowed),allow_credentials=True,
            allow_methods=['GET','POST','PUT','DELETE','OPTIONS'],
            allow_headers=['Authorization','Content-Type','X-CSRF-Token','X-Resolv-Widget','Idempotency-Key','X-Ops-Tenant'])
        await wrapped(scope,receive,send)
