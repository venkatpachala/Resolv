"""Synthetic policy HTTP transport for the disposable browser fixture only."""
from contextlib import contextmanager
import socket
from unittest.mock import patch


@contextmanager
def synthetic_policy_http():
    from controlplane import knowledge_fetch

    def resolve(host, timeout):
        if host != 'policies.example.test':
            # Preserve real local/reserved-address rejection without outbound DNS.
            if host in {'127.0.0.1', 'localhost'}:
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 443))]
            raise ValueError('Synthetic fixture supports only https://policies.example.test/returns')
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443))]

    def request(host, address, path, deadline):
        if path=='/redirect':return 302, {'location':'/returns'}, b''
        if path=='/loop':return 302, {'location':'/loop'}, b''
        if path=='/empty':return 200, {'content-type':'text/html'}, b'<nav>Only navigation</nav>'
        if path=='/timeout':raise TimeoutError('synthetic fixture timeout')
        if path=='/badtype':return 200, {'content-type':'application/octet-stream'}, b'unsupported'
        if host != 'policies.example.test' or path != '/returns':
            raise ValueError('Synthetic policy page not found')
        return 200, {'content-type':'text/html'}, b'<nav>irrelevant navigation</nav><h1>Synthetic website returns</h1><p>Returns require photographs within seven days.</p><script>untrusted active content</script>'

    with patch.object(knowledge_fetch, '_resolve', resolve), patch.object(knowledge_fetch, '_request', request):
        yield
