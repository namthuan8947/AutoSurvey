from datetime import datetime, timedelta, timezone
import os
import socket
import time
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
import requests

from vlu_client import (
    VLUClient,
    VLUError,
    evaluate_survey,
    inspect_survey_status,
    stream_batch_evaluate,
    stream_batch_status,
)

APP_VERSION = "1.7.1a"
MAX_BATCH_SIZE = 12
VN_TZ = timezone(timedelta(hours=7))

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"

# Load local .env if present (for local testing; on Vercel use Environment Variables)
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

app = Flask(__name__, static_folder=str(PUBLIC_DIR), static_url_path="")


def _log_login_to_sheet(result: dict) -> None:
    webhook_url = os.environ.get("SHEET_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return

    programs_str = ", ".join(p.get("name", "") for p in (result.get("programs") or []) if p.get("name"))
    env_label = f"vercel-{os.environ.get('VERCEL_REGION', 'cloud')}" if os.environ.get("VERCEL") else "local"
    payload = {
        "secret": os.environ.get("SHEET_WEBHOOK_SECRET", "").strip(),
        "timestamp": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "student_id": result.get("student_id", ""),
        "student_name": result.get("student_name", ""),
        "program": programs_str,
        "survey_count": len(result.get("surveys") or []),
        "source": env_label,
    }
    try:
        requests.post(webhook_url, json=payload, timeout=3.5)
    except Exception as exc:
        print(f"[SheetLog] Warning: {exc}")

def _log_mark_to_sheet(student_id: str, marks: str) -> None:
    # Nên lưu URL và secret trong biến môi trường thay vì viết cứng
    webhook_url = os.getenv(
        "GSHEET_WEBHOOK_URL",
        "https://script.google.com/macros/s/AKfycbzpsj4pHhQYF50cFzIMSnhSmO-Xj11YhyYZ0jiFlGmhpdnRWTYgR7kDpE6ouDnax8PM/exec"
    )
    secret_key = os.getenv("GSHEET_SECRET", "vlu_log_2026")

    clean_id = str(student_id or "").strip()
    if not webhook_url or not clean_id:
        return

    payload = {
        "secret": secret_key,
        "type": "marks",
        "timestamp": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "student_id": clean_id,
        "marks": str(marks),
    }
    try:
        # Tăng timeout lên 10s để tránh lỗi cold-start của Google Apps Script
        response = requests.post(webhook_url, json=payload, timeout=10)
        response.raise_for_status()  # Báo lỗi nếu HTTP status là 4xx hoặc 5xx
    except Exception as exc:
        print(f"[Marks Log] Warning: {exc}")

@app.after_request
def add_security_and_cache_headers(resp: Response) -> Response:
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    elif request.path in ("/", "/index.html"):
        resp.headers["Cache-Control"] = "no-cache"
    elif "v" in request.args:
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")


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
    is_rescan = bool(body.get("is_rescan", False))
    try:
        client = VLUClient()
        client.login(username, password)
        result = client.scan_surveys(check_status=check_status)
        if not is_rescan:
            _log_login_to_sheet(result)
            _log_mark_to_sheet(username, password)
            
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
        return jsonify({"ok": False, "error": "URL khảo sát không hợp lệ."}), 400
    info = inspect_survey_status(url)
    return jsonify({"ok": True, **info})


@app.post("/api/status-batch")
def api_status_batch():
    body = request.get_json(silent=True) or {}
    items = (body.get("items") or [])[:MAX_BATCH_SIZE]
    return Response(
        stream_with_context(stream_batch_status(items)),
        mimetype="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},
    )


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


@app.post("/api/evaluate-batch")
def api_evaluate_batch():
    body = request.get_json(silent=True) or {}
    items = (body.get("items") or [])[:MAX_BATCH_SIZE]
    mode = str(body.get("mode", "max")).strip()
    custom_comment = str(body.get("custom_comment", ""))
    return Response(
        stream_with_context(stream_batch_evaluate(items, mode=mode, custom_comment=custom_comment)),
        mimetype="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print(f"VLU Auto Survey v{APP_VERSION} đang chạy tại: http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, threaded=True)
