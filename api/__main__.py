"""uv run python -m api   → http://127.0.0.1:8000 (this machine only; the description never leaves it)."""

import argparse
import threading
import webbrowser

import uvicorn

from .app import create_app


def main() -> None:
    ap = argparse.ArgumentParser(description="Clinical Trial Searcher: local web app")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}/"
    print(f"Clinical Trial Searcher: {url}  (local only; Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(1.5, webbrowser.open, args=[url]).start()
    # access_log off: request lines would show only paths, but nothing about a search should be written anywhere.
    uvicorn.run(create_app(warm=True), host="127.0.0.1", port=a.port, access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
