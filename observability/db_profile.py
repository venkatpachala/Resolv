"""Opt-in DB measurement for qualification; no statement values or credentials retained."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter
from sqlalchemy import event
from sqlalchemy.pool import QueuePool

_stats=ContextVar('db_profile',default=None)


class ProfilePool(QueuePool):
    def _do_get(self):
        start=perf_counter()
        try:return super()._do_get()
        finally:
            stats=_stats.get()
            if stats is not None:stats['acquisition_seconds']+=perf_counter()-start


@contextmanager
def measure(engine):
    stats={'statements':0,'transactions':0,'checkouts':0,'database_seconds':0.0,'acquisition_seconds':0.0}
    token=_stats.set(stats)
    def before(conn,cursor,statement,parameters,context,many):context._profile_start=perf_counter()
    def after(conn,cursor,statement,parameters,context,many):
        if _stats.get()is not None:
            stats['statements']+=1;stats['database_seconds']+=perf_counter()-context._profile_start
    def begin(conn):stats['transactions']+=1
    def checkout(*args):stats['checkouts']+=1
    for name,fn in [('before_cursor_execute',before),('after_cursor_execute',after),('begin',begin),('checkout',checkout)]:event.listen(engine,name,fn)
    try:yield stats
    finally:
        for name,fn in [('before_cursor_execute',before),('after_cursor_execute',after),('begin',begin),('checkout',checkout)]:event.remove(engine,name,fn)
        _stats.reset(token)
