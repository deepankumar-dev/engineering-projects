"""Inject the shared 3D/animation layer into any Flask or ASGI (FastAPI) app's HTML responses."""
import os

_D = os.path.dirname(os.path.abspath(__file__))


def _tags():
    css = open(os.path.join(_D, "fx3d.css"), encoding="utf-8").read()
    js = open(os.path.join(_D, "fx3d.js"), encoding="utf-8").read()
    return "<style id='fx3d-css'>%s</style>" % css, "<script id='fx3d-js'>%s</script>" % js


def inject(html):
    if "fx3d-css" in html or "<body" not in html.lower():
        return html
    css, js = _tags()
    i = html.lower().rfind("</body>")
    html = html[:i] + js + html[i:] if i != -1 else html + js
    j = html.lower().find("</head>")
    return html[:j] + css + html[j:] if j != -1 else css + html


def install_flask(app):
    @app.after_request
    def _fx(resp):
        if resp.mimetype == "text/html" and resp.status_code == 200:
            resp.direct_passthrough = False
            resp.set_data(inject(resp.get_data(as_text=True)))
        return resp
    return app


def install_asgi(app):
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import Response

    class FX(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            r = await call_next(request)
            if r.headers.get("content-type", "").startswith("text/html"):
                body = b"".join([c async for c in r.body_iterator]).decode("utf-8", "replace")
                h = {k: v for k, v in r.headers.items() if k.lower() not in ("content-length", "content-type")}
                return Response(inject(body), status_code=r.status_code, headers=h, media_type="text/html")
            return r

    app.add_middleware(FX)
    return app
