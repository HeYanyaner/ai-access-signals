"""网页入口（Flask）。

运行：python app.py            → http://127.0.0.1:5000
     python app.py --port 8080
"""
from __future__ import annotations

import argparse

from ai_signals import pipeline, storage
from webapp import create_app

app = create_app()

if __name__ == "__main__":
    with storage.connect() as con:   # first run: create the database, import site and crawler lists
        pipeline.init_db(con)
    ap = argparse.ArgumentParser(description="AI crawler signals web app")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
