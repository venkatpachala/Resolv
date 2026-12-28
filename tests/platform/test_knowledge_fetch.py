"""Deterministic SSRF, redirect, DNS and content checks; no network requests."""
import socket
import pytest
from controlplane import knowledge_fetch as fetch


def answers(ip):
    return [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip,443))]


@pytest.mark.parametrize('url', ['http://public.test/p', 'https://user:password@public.test/p',
    'https://public.test:8443/p', 'file:///etc/passwd', 'https://public.test/p#token', 'https://public.test/\r\nhost:bad'])
def test_url_restrictions(url):
    with pytest.raises(ValueError):
        fetch.target(url)


@pytest.mark.parametrize('ip',['127.0.0.1','10.0.0.1','169.254.169.254','100.64.0.1','192.168.1.1','::1','::ffff:127.0.0.1','fe80::1','2001:db8::1','224.0.0.1','ff02::1','64:ff9b::7f00:1','2002:7f00:1::1'])
def test_non_public_dns_rejected(monkeypatch, ip):
    monkeypatch.setattr(fetch.socket,'getaddrinfo',lambda *a,**k: answers(ip))
    with pytest.raises(ValueError,match='blocked'):
        fetch.target('https://policy.test')


def test_mixed_dns_and_redirect_to_internal_rejected(monkeypatch):
    monkeypatch.setattr(fetch.socket,'getaddrinfo',lambda host,*a,**k: answers('8.8.8.8') + (answers('127.0.0.1') if host == 'private.test' else []))
    monkeypatch.setattr(fetch,'_request',lambda *a: (302,{'location':'https://private.test/'},b''))
    with pytest.raises(ValueError,match='blocked'):
        fetch.fetch('https://public.test/p')


def test_fetch_pins_address_strips_scripts_and_limits_redirects(monkeypatch):
    monkeypatch.setattr(fetch.socket,'getaddrinfo',lambda *a,**k: answers('8.8.8.8'))
    seen=[]
    def request(host, address, path, deadline):
        seen.append((host,address[4][0],path))
        return 200, {'content-type':'text/html'}, b'<h1>Returns</h1><p>Thirty days.</p><script>financial approval</script>'
    monkeypatch.setattr(fetch,'_request',request)
    url,text = fetch.fetch('https://public.test/returns')
    assert text == 'Returns\nThirty days.' and seen == [('public.test','8.8.8.8','/returns')]
    monkeypatch.setattr(fetch,'_request',lambda *a: (302,{'location':'/again'},b''))
    with pytest.raises(ValueError,match='redirect limit'):
        fetch.fetch(url)


@pytest.mark.parametrize('mime,body',[('application/pdf',b'%PDF'),('text/plain',b''),('text/plain',b'x'*100001)])
def test_content_bounds(monkeypatch,mime,body):
    monkeypatch.setattr(fetch.socket,'getaddrinfo',lambda *a,**k: answers('8.8.8.8'))
    monkeypatch.setattr(fetch,'_request',lambda *a: (200,{'content-type':mime},body))
    with pytest.raises(ValueError):
        fetch.fetch('https://public.test/')


def test_transport_uses_pinned_socket_original_tls_host_and_identity_body(monkeypatch):
    from io import BytesIO
    seen={}
    class Socket:
        def settimeout(self,value): assert value>0
        def connect(self,value): seen['address']=value
        def close(self): pass
        def shutdown(self,*args): pass
    class Context:
        def wrap_socket(self,raw,server_hostname):
            seen['tls_host']=server_hostname
            return raw
    class Response:
        status=200
        def __init__(self): self.body=BytesIO(b'Policy text')
        def getheaders(self): return [('Content-Type','text/plain'),('Content-Length','11')]
        def read1(self,size): return self.body.read(size)
        def close(self): self.body.close()
    class Connection:
        def __init__(self,host,timeout,context): self._context=context; self.sock=None;seen['host']=host
        def request(self,method,path,headers):seen.update(method=method,path=path,headers=headers)
        def getresponse(self):return Response()
        def close(self):pass
    monkeypatch.setattr(fetch.socket,'socket',lambda *args:Socket())
    monkeypatch.setattr(fetch.ssl,'create_default_context',lambda:Context())
    monkeypatch.setattr(fetch.http.client,'HTTPSConnection',Connection)
    status,headers,body=fetch._request('public.test',answers('8.8.8.8')[0],'/returns',fetch.time.monotonic()+2)
    assert body==b'Policy text' and status==200
    assert seen['address']==('8.8.8.8',443) and seen['tls_host']==seen['host']=='public.test'
    assert seen['headers']['Accept-Encoding']=='identity' and 'Authorization' not in seen['headers']
