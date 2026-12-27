"""Opt-in, parameter-free runtime diagnostics for bounded qualification only.

No listeners or wrappers are installed merely by importing this module. Stage
exclusive times subtract nested spans; SQL fingerprints contain no literal values.
"""
from __future__ import annotations
from collections import defaultdict
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from functools import wraps
import hashlib, inspect, re, sys, time
from pathlib import Path
from sqlalchemy import event

_current = ContextVar('runtime_profile', default=None)
_stack = ContextVar('runtime_profile_spans', default=())
ROOT = Path(__file__).resolve().parents[1]


def fingerprint(statement):
    text = re.sub(r"\$[A-Za-z_0-9]*\$.*?\$[A-Za-z_0-9]*\$", '?', statement, flags=re.S)
    text = re.sub(r"'(?:''|[^'])*'", '?', text)
    text = re.sub(r'/\*.*?\*/|--[^\n]*', ' ', text, flags=re.S)
    text = re.sub(r'\b\d+(?:\.\d+)?\b', '?', text)
    return re.sub(r'\s+', ' ', text).strip()[:3000]


@contextmanager
def span(name):
    stats = _current.get()
    if stats is None:
        yield
        return
    frame = {'name': name, 'children': 0.0}
    parents = _stack.get()
    token = _stack.set(parents + (frame,))
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        _stack.reset(token)
        row = stats['stages'].setdefault(name, {'calls': 0, 'inclusive_seconds': 0.0, 'exclusive_seconds': 0.0})
        row['calls'] += 1
        row['inclusive_seconds'] += elapsed
        row['exclusive_seconds'] += max(0.0, elapsed - frame['children'])
        if parents:
            parents[-1]['children'] += elapsed


def _wrapped(fn, name):
    if inspect.iscoroutinefunction(fn):
        @wraps(fn)
        async def async_fn(*args, **kwargs):
            with span(name):return await fn(*args, **kwargs)
        return async_fn
    @wraps(fn)
    def sync_fn(*args, **kwargs):
        with span(name):return fn(*args, **kwargs)
    return sync_fn


def caller():
    frame = sys._getframe(2)
    while frame:
        p = Path(frame.f_code.co_filename)
        if p.is_relative_to(ROOT) and '.venv' not in p.parts and p != Path(__file__):
            return str(p.relative_to(ROOT)) + ':' + str(frame.f_lineno) + ':' + frame.f_code.co_name
        frame = frame.f_back
    return 'external'


@contextmanager
def instrument(engine, functions=()):
    """Install once around a benchmark batch; per-request ContextVars isolate stats.

    DBAPI commit/rollback are timed at SQLAlchemy's dialect boundary, including
    actual driver waits. Pool.connect includes ping/creation/wait and is not added
    a second time to SQL execution. No query parameters or bind values are saved.
    """
    with ExitStack() as changes:
        def replace(obj, attr, value):
            original = getattr(obj, attr)
            setattr(obj, attr, value)
            changes.callback(setattr, obj, attr, original)
            return original
        def timed_method(obj, attr, label, counter=None):
            original = getattr(obj, attr)
            @wraps(original)
            def method(*args, **kwargs):
                stats = _current.get()
                if stats is not None and counter:stats[counter] += 1
                with span(label):return original(*args, **kwargs)
            replace(obj, attr, method)
        timed_method(engine.pool, 'connect', 'pool.acquire')
        timed_method(engine.dialect, 'do_commit', 'db.commit', 'commits')
        timed_method(engine.dialect, 'do_rollback', 'db.rollback', 'rollbacks')
        from sqlalchemy.orm import loading
        original_processor = loading._instance_processor
        def processor(*args, **kwargs):
            fn = original_processor(*args, **kwargs)
            @wraps(fn)
            def row(*a, **kw):
                stats = _current.get()
                if stats is not None:stats['orm_rows'] += 1
                with span('orm.materialize'):return fn(*a, **kw)
            return row
        replace(loading, '_instance_processor', processor)
        active = {'count': 0}
        def begin(conn):
            stats = _current.get()
            if stats is not None:stats['transactions'] += 1
        def rollback_event(conn):
            stats = _current.get()
            if stats is not None:stats['transaction_rollbacks'] += 1
        def checkout(conn, record, proxy):
            active['count'] += 1
            stats = _current.get()
            if stats is not None:
                stats['checkouts'] += 1
                stats['peak_pool_occupancy'] = max(stats['peak_pool_occupancy'], active['count'])
                record.info['phase4_checkout'] = (stats, time.perf_counter())
        def checkin(conn, record):
            active['count'] = max(0, active['count'] - 1)
            item = record.info.pop('phase4_checkout', None)
            if item:
                stats, start = item
                stats['checkins'] += 1
                stats['connection_held_seconds'] += time.perf_counter() - start
        def before(conn, cursor, statement, parameters, context, many):
            if _current.get() is None:return
            context._p4_span = span('db.execute')
            context._p4_span.__enter__()
            context._p4_start = time.perf_counter()
            context._p4_fingerprint = fingerprint(statement)
            context._p4_caller = caller()
        def complete(context, failed=False):
            stats = _current.get()
            if stats is None or not hasattr(context, '_p4_span'):return
            elapsed = time.perf_counter() - context._p4_start
            sql = context._p4_fingerprint
            key = hashlib.sha256(sql.encode()).hexdigest()[:16]
            q = stats['queries'].setdefault(key, {'fingerprint': sql, 'durations': [], 'callers': {}, 'failures': 0})
            q['durations'].append(elapsed)
            q['callers'][context._p4_caller] = q['callers'].get(context._p4_caller, 0) + 1
            q['failures'] += int(failed)
            stats['statements'] += 1
            context._p4_span.__exit__(None, None, None)
            del context._p4_span
        def after(conn, cursor, statement, parameters, context, many):complete(context)
        def error(exception_context):complete(exception_context.execution_context, True)
        for name, fn in [('begin', begin), ('rollback', rollback_event), ('checkout', checkout), ('checkin', checkin), ('before_cursor_execute', before), ('after_cursor_execute', after), ('handle_error', error)]:
            event.listen(engine, name, fn)
            changes.callback(event.remove, engine, name, fn)
        # Patch direct imports as well as module attributes, leaving production
        # sources untouched. Only explicitly selected application functions enter.
        for obj, attr, label in functions:
            original = getattr(obj, attr)
            wrapper = _wrapped(original, label)
            replace(obj, attr, wrapper)
            if inspect.ismodule(obj):
                for module in list(sys.modules.values()):
                    if module is None or not getattr(module, '__file__', None):continue
                    path = Path(module.__file__)
                    if not path.is_relative_to(ROOT) or '.venv' in path.parts:continue
                    for key, value in list(vars(module).items()):
                        if value is original:replace(module, key, wrapper)
        yield


@contextmanager
def measure():
    stats = dict(statements=0, transactions=0, commits=0, rollbacks=0, transaction_rollbacks=0, checkouts=0, checkins=0,
                 peak_pool_occupancy=0, connection_held_seconds=0., orm_rows=0, stages={}, queries={})
    token = _current.set(stats)
    start, cpu = time.perf_counter(), time.process_time()
    try:
        with span('request.total'):yield stats
    finally:
        stats['wall_seconds'] = time.perf_counter() - start
        stats['process_cpu_seconds'] = time.process_time() - cpu
        stats['approximate_db_interactions'] = stats['statements'] + stats['commits'] + stats['rollbacks']
        stats['round_trip_limit'] = 'Approximation; driver BEGIN, ping, TLS and pooler protocol may add interactions. Not a network packet count.'
        _current.reset(token)
