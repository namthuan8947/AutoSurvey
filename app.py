import json
import os
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from vlu_client import VLUClient, VLUError, evaluate_survey

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


class AppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/api/health":
            self._send_json({"ok": True})
            return
        if self.path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self) -> None:
        try:
            body = self._read_json_body()
        except Exception:
            self._send_json({"ok": False, "error": "Dữ liệu JSON không hợp lệ."}, HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/scan":
            username = str(body.get("username", "")).strip()
            password = str(body.get("password", ""))
            try:
                client = VLUClient()
                client.login(username, password)
                result = client.scan_surveys()
                self._send_json({"ok": True, **result})
            except VLUError as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Lỗi hệ thống: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if self.path == "/api/evaluate":
            url = str(body.get("url", "")).strip()
            mode = str(body.get("mode", "max")).strip()
            custom_comment = str(body.get("custom_comment", ""))
            if not url.startswith("https://survey.vlu.edu.vn/"):
                self._send_json(
                    {"ok": False, "error": "URL khảo sát không hợp lệ (phải thuộc survey.vlu.edu.vn)."},
                    HTTPStatus.BAD_REQUEST,
                )
                return
            try:
                res = evaluate_survey(url, mode=mode, custom_comment=custom_comment)
                self._send_json(res)
            except VLUError as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Lỗi đánh giá: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        self._send_json({"ok": False, "error": "Endpoint không tồn tại."}, HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args) -> None:
        print(f"[VLU-AutoSurvey] {self.address_string()} - {format % args}")


def main() -> None:
    port = int(os.environ.get("PORT", "5050"))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    print(f"VLU Auto Survey đang chạy tại: http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
