"""kp-json-v1 canonicalization and domain-separated SHA256. Not RFC 8785."""
import hashlib
import json
import re
from enum import Enum


class Domain(str, Enum):
    CONFIGURATION = 'configuration-v1'
    EMBEDDING_SPACE = 'embedding-space-v1'
    EMBEDDING_INPUT = 'embedding-input-v1'
    SOURCE = 'source-material-v1'
    REQUEST = 'processing-request-v1'
    CHUNK_PLAN = 'chunk-plan-v1'
    EMBEDDING_MANIFEST = 'embedding-manifest-v1'
    EXECUTION_POLICY = 'execution-policy-v1'
    ENQUEUE_ENVELOPE = 'enqueue-envelope-v1'
    EMBEDDING_RUN_MANIFEST = 'embedding-run-manifest-v1'


def canonical_bytes(value: object) -> bytes:
    """Exact Unicode, codepoint-sorted keys, integer-only numeric JSON, explicit nulls.

    No implicit NFC normalization or float spelling. Reject invalid UTF-8 scalar
    strings, bool-as-int confusion, non-string keys, cycles and excessive nesting.
    """
    def check(item, depth=0):
        if depth > 32:
            raise ValueError('canonical nesting limit exceeded')
        if item is None or type(item) is bool:
            return
        if type(item) is int:
            if abs(item) > 2**53 - 1:
                raise ValueError('canonical integer outside interoperable range')
            return
        if type(item) is str:
            item.encode('utf-8', errors='strict')
            return
        if type(item) in (list, tuple):
            for child in item:
                check(child, depth + 1)
            return
        if type(item) is dict:
            for key, child in item.items():
                if type(key) is not str:
                    raise ValueError('canonical object keys must be strings')
                check(key, depth + 1)
                check(child, depth + 1)
            return
        raise ValueError('unsupported canonical value (floats are prohibited)')
    check(value)
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def fingerprint(domain: Domain, value: object) -> str:
    if not isinstance(domain, Domain):
        raise ValueError('a registered fingerprint domain is required')
    return hashlib.sha256(b'resolv.knowledge\0kp-json-v1\0' + domain.value.encode('ascii') + b'\0' + canonical_bytes(value)).hexdigest()


def text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8', errors='strict')).hexdigest()


def require_digest(value: str) -> str:
    if not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('expected lowercase SHA256')
    return value
