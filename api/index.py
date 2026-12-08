"""Vercel entry point: every request is routed here by vercel.json.

vercel.json rewrites /anything to /api/index?__path=anything, so Flask may see the path
/api/index instead of the page that was asked for. The small wrapper below puts the real
path back before Flask handles the request.
"""
import os
import sys
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cip import create_app  # noqa: E402

flask_app = create_app()


def app(environ, start_response):
    params = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
    original = [v for k, v in params if k == "__path"]
    if original:
        environ["PATH_INFO"] = "/" + original[0].lstrip("/")
        environ["QUERY_STRING"] = urlencode([(k, v) for k, v in params if k != "__path"])
    return flask_app(environ, start_response)
