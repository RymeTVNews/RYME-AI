"""Faux fastapi / pydantic minimaux pour tester le câblage de ryme_ai.app sans installer fastapi."""
import sys
import types


def install():
    def mod(name, **kw):
        m = types.ModuleType(name)
        m.__dict__.update(kw)
        sys.modules[name] = m
        return m

    class App:
        def __init__(s, **k):
            s.routes = {}
            s.startup = []
        def _d(s, method):
            def deco(path):
                def w(fn):
                    s.routes[(method, path)] = fn
                    return fn
                return w
            return deco
        def __getattr__(s, n):
            if n in ("get", "post", "delete", "put"):
                return s._d(n)
            raise AttributeError(n)
        def on_event(s, ev):
            return lambda fn: fn
        def mount(s, *a, **k):
            pass

    class HTTPException(Exception):
        def __init__(s, status_code=500, detail=""):
            s.status_code, s.detail = status_code, detail

    class BM:
        def __init__(s, **k):
            for c in reversed(type(s).__mro__):
                for n in getattr(c, "__annotations__", {}):
                    setattr(s, n, k[n] if n in k else getattr(type(s), n, None))
        def model_dump(s):
            return dict(s.__dict__)

    mod("fastapi", FastAPI=App, HTTPException=HTTPException)
    mod("fastapi.responses", FileResponse=lambda p, **k: ("file", str(p)), JSONResponse=dict,
        StreamingResponse=lambda it, media_type=None: list(it))
    mod("fastapi.staticfiles", StaticFiles=lambda **k: None)
    mod("pydantic", BaseModel=BM)
