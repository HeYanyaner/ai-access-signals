"""Flask 网页应用。运行：python app.py（或 flask --app app run）。"""
from __future__ import annotations

from urllib.parse import urlencode

from flask import Flask, g, request

from . import i18n


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY="aisignals-local", JSON_AS_ASCII=False)
    if test_config:
        app.config.update(test_config)

    @app.before_request
    def pick_language():
        lang = request.args.get("lang") or request.cookies.get("lang") or i18n.DEFAULT_LANG
        g.lang = lang if lang in i18n.LANGS else i18n.DEFAULT_LANG
        g.set_lang_cookie = "lang" in request.args

    @app.after_request
    def remember_language(resp):
        if getattr(g, "set_lang_cookie", False):
            resp.set_cookie("lang", g.lang, max_age=365 * 24 * 3600, samesite="Lax")
        return resp

    @app.context_processor
    def inject_helpers():
        lang = getattr(g, "lang", i18n.DEFAULT_LANG)

        def switch_url():
            args = request.args.to_dict()
            args["lang"] = "en" if lang == "zh" else "zh"
            return request.path + "?" + urlencode(args)

        return {
            "lang": lang,
            "t": lambda key, **kw: i18n.t(key, lang, **kw),
            "tr": lambda s: i18n.tr(s, lang),
            "period_label": lambda p: i18n.period_label(p, lang),
            "purpose_label": lambda p: i18n.purpose_label(p, lang),
            "switch_url": switch_url,
        }

    from .views import bp
    app.register_blueprint(bp)
    return app
