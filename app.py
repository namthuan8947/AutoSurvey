import os
import socket
import time
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

from vlu_client import VLUClient, VLUError, evaluate_survey, inspect_survey_status

APP_VERSION = "1.5.0"

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="")


@app.after_request
def add_security_and_cache_headers(resp: Response) -> Response:
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    elif request.path in ("/", "/index.html"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/api/health")
def health():
    return jsonify({"ok": True, "version": APP_VERSION})


@app.get("/api/ping")
def api_ping():
    vlu_ms = None
    try:
        t0 = time.perf_counter()
        with socket.create_connection(("online.vlu.edu.vn", 443), timeout=4):
            vlu_ms = round((time.perf_counter() - t0) * 1000)
    except OSError:
        vlu_ms = None
    return jsonify({"ok": True, "vlu_ms": vlu_ms})


@app.get("/api/version")
def api_version():
    commit_sha = os.environ.get("VERCEL_GIT_COMMIT_SHA", "")[:7]
    region = os.environ.get("VERCEL_REGION", "")
    return jsonify({
        "ok": True,
        "version": APP_VERSION,
        "commit": commit_sha,
        "region": region,
    })


@app.post("/api/scan")
def api_scan():
    body = request.get_json(silent=True) or {}
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    check_status = bool(body.get("check_status", False))
    try:
        client = VLUClient()
        client.login(username, password)
        result = client.scan_surveys(check_status=check_status)
        return jsonify({"ok": True, **result})
    except VLUError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Lỗi hệ thống: {exc}"}), 500


@app.post("/api/status")
def api_status():
    body = request.get_json(silent=True) or {}
    url = str(body.get("url", "")).strip()
    if not url.startswith("https://survey.vlu.edu.vn/"):
        return (
            jsonify({"ok": False, "error": "URL khảo sát không hợp lệ."}),
            400,
        )
    info = inspect_survey_status(url)
    return jsonify({"ok": True, **info})


@app.post("/api/evaluate")
def api_evaluate():
    body = request.get_json(silent=True) or {}
    url = str(body.get("url", "")).strip()
    mode = str(body.get("mode", "max")).strip()
    custom_comment = str(body.get("custom_comment", ""))
    if not url.startswith("https://survey.vlu.edu.vn/"):
        return (
            jsonify({"ok": False, "error": "URL khảo sát không hợp lệ (phải thuộc survey.vlu.edu.vn)."}),
            400,
        )
    try:
        res = evaluate_survey(url, mode=mode, custom_comment=custom_comment)
        return jsonify(res)
    except VLUError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Lỗi đánh giá: {exc}"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print(f"VLU Auto Survey v{APP_VERSION} đang chạy tại: http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, threaded=True)
