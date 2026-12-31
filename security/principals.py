"""Route-family authentication gate; resource checks remain in existing services."""
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import HTTPException
from fastapi.responses import JSONResponse


class PrincipalBoundary(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        if request.method=='OPTIONS':return await call_next(request)
        path=request.url.path
        try:
            if path=='/app' or path.startswith('/app/'):
                from identity.owner_session import read_owner
                if not read_owner(request.cookies.get('d2c_owner')):
                    from fastapi.responses import RedirectResponse
                    from gateway.owner_ui import SETUP_BRAND, login_location
                    if path=='/app/brand' and request.query_params.get('setup')=='1':path=SETUP_BRAND
                    return RedirectResponse(login_location(path, expired=bool(request.cookies.get('d2c_owner'))), status_code=303)
            if path in {'/v1/auth/session','/v1/auth/password'}:
                from identity.security_sessions import lookup
                if request.headers.get('authorization') or not lookup(request.cookies.get('d2c_owner'),'owner'):
                    if path == '/v1/auth/password':
                        from gateway.owner_ui import has_form_body, login_location
                        if has_form_body(request):
                            from fastapi.responses import RedirectResponse
                            return RedirectResponse(login_location('/app/account', expired=True), status_code=303)
                    raise HTTPException(401,'Owner session required')
            if path.startswith('/v1/ops/') and path!='/v1/ops/login':
                from gateway.routers.security_operations import ops
                ops(request)
            if path.startswith(('/v1/desk/','/v1/knowledge','/v1/customer/evidence/','/v1/tenant/')) or path in {'/v1/me','/v1/sandbox/run','/v1/webhooks'}:
                from gateway.routers.desk import staff
                staff(request)
            if path.startswith('/v1/customer/') and not path.startswith('/v1/customer/evidence/'):
                from gateway.routers.customer import customer
                customer(request)
        except HTTPException as exc:
            from gateway.errors import envelope
            return JSONResponse(envelope(request,exc.status_code,str(exc.detail)),status_code=exc.status_code)
        return await call_next(request)


def route_domain(path,method):
    if path.startswith('/v1/ops/')and path!='/v1/ops/login':return 'ops'
    if path in {"/v1/auth/verify-email", "/v1/auth/resend-verification", "/verify-email"}:
        return "pending-registration"
    if path in {"/v1/auth/google/start", "/v1/auth/google/callback"}:
        return "public"
    if path.startswith('/v1/auth/')and path not in {'/v1/auth/forgot-password','/v1/auth/reset-password'}:return 'owner'
    if path.startswith('/v1/customer/evidence/'):return 'staff'
    if path.startswith('/v1/customer/'):return 'customer'
    if path=='/app'or path.startswith('/app/'):return 'owner-browser'
    if path.startswith(('/v1/desk/','/v1/knowledge','/v1/cases/','/v1/workflows/','/v1/approvals','/v1/interactions','/v1/analytics/','/interactions/')):return 'staff'
    if path in {'/v1/me','/v1/sandbox/run','/v1/webhooks','/v1/tenant/kill','/v1/tenant/restore'}:return 'staff'
    if path=='/v1/sessions':return 'tenant-bearer-only'
    if path in {'/chat','/chat/stream','/v1/chat'}:return 'customer-or-tenant'
    if path=='/metrics':return 'metrics-secret'
    return 'public'
