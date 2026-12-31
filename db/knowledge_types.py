"""Dialect-specific storage expressions, not retrieval or embedding services."""
from sqlalchemy import Boolean, String
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement


class JSONKind(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(JSONKind, "postgresql")
def _pg_json(element, compiler, **kw):
    return "jsonb_typeof(%s)" % compiler.process(element.clauses, **kw)


@compiles(JSONKind, "sqlite")
def _sqlite_json(element, compiler, **kw):
    return "json_type(%s)" % compiler.process(element.clauses, **kw)


class SHA256Valid(FunctionElement):
    type = Boolean()
    inherit_cache = True


@compiles(SHA256Valid, "postgresql")
def _pg_digest(element, compiler, **kw):
    value = compiler.process(element.clauses, **kw)
    return "(%s ~ '^[0-9a-f]{64}$')" % value


@compiles(SHA256Valid, "sqlite")
def _sqlite_digest(element, compiler, **kw):
    value = compiler.process(element.clauses, **kw)
    return "(length(%s) = 64 AND %s NOT GLOB '*[^0-9a-f]*')" % (value, value)


class SearchText(FunctionElement):
    type = String()
    inherit_cache = True


@compiles(SearchText, "postgresql")
def _pg_search(element, compiler, **kw):
    return "to_tsvector('simple'::regconfig, %s)" % compiler.process(element.clauses, **kw)


@compiles(SearchText, "sqlite")
def _sqlite_search(element, compiler, **kw):
    # Explicit test adapter: stored text, not PostgreSQL full-text semantics.
    return compiler.process(element.clauses, **kw)


class VectorLength(FunctionElement):
    inherit_cache = True


@compiles(VectorLength, "postgresql")
def _pg_length(element, compiler, **kw):
    return "public.vector_dims(%s)" % compiler.process(element.clauses, **kw)


@compiles(VectorLength, "sqlite")
def _sqlite_length(element, compiler, **kw):
    return "json_array_length(%s)" % compiler.process(element.clauses, **kw)
