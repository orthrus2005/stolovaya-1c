"""Serve the coursework API on loopback using its original 1C infobase."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

CLIENT = Path("/Applications/1cv8t.localized/8.3.27.1606/1cv8ct.app/Contents/MacOS/1cv8ct")

BASE = Path(__file__).resolve().parent
PREFIX = "/stolovaya/hs/api/v1"
ROUTES = {f"{PREFIX}/dishes": "dishes", f"{PREFIX}/stock": "stock", f"{PREFIX}/total": "total", f"{PREFIX}/roles": "roles"}


class Bridge:
    def __init__(self, folder, process):
        self.folder = folder
        self.process = process
        self.failed = False

    def wait_for(self, name, timeout):
        target = self.folder / name
        deadline = time.monotonic() + timeout
        while not target.is_file():
            if self.process.poll() is not None:
                raise RuntimeError("Сеанс 1С завершился")
            if time.monotonic() >= deadline:
                raise TimeoutError("Истекло ожидание ответа 1С")
            time.sleep(0.1)
        return target

    def request(self, resource, payload=""):
        if self.failed:
            return 503, error("restart_required")
        request = self.folder / "request.tmp"
        request.write_text(resource + "\n" + payload + "\n", encoding="utf-8")
        request.rename(self.folder / "request")
        try:
            response = self.wait_for("response", 15)
            status, body = response.read_text(encoding="utf-8-sig").split("\n", 1)
            response.unlink()
            return int(status), body.encode("utf-8")
        except TimeoutError:
            self.failed = True
            return 504, error("1c_timeout")
        except (RuntimeError, OSError, ValueError):
            self.failed = True
            return 503, error("1c_unavailable")


def error(code):
    return json.dumps({"error": code}).encode("utf-8")


class API(BaseHTTPRequestHandler):
    def reply(self, status, body, *, send_body=True, allow=None):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if allow:
            self.send_header("Allow", allow)
        self.end_headers()
        if send_body:
            self.wfile.write(body)

    def dispatch(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.reply(400, error("invalid_host"))
            return
        try:
            resource = ROUTES.get(urlsplit(self.path).path)
        except ValueError:
            self.reply(400, error("invalid_path"))
            return
        if resource is None:
            return self.reply(404, error("not_found"))
        allowed = "POST" if resource == "total" else "GET"
        if self.command != allowed:
            return self.reply(405, error("method_not_allowed"), allow=allowed,
                              send_body=self.command != "HEAD")
        payload = ""
        if self.command == "POST":
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, error("expected_json"))
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    return self.reply(400, error("invalid_length"))
                body = self.rfile.read(length).decode("utf-8")
                payload = json.dumps(json.loads(body), ensure_ascii=False, allow_nan=False)
            except (ValueError, RecursionError):
                return self.reply(400, error("invalid_json"))
        self.reply(*self.server.bridge.request(resource, payload))

    do_GET = do_POST = dispatch
    do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = dispatch

    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--console", action="store_true")
    parser.add_argument("--port", type=int, default=8088)
    parser.add_argument("--user", choices=("Повар", "Кладовщик", "Кассир"), default="Повар")
    args = parser.parse_args()
    if not (BASE / "1Cv8.1CD").is_file():
        parser.error(f"Не найдена база {BASE}")

    with HTTPServer(("127.0.0.1", args.port), API) as server:
        with tempfile.TemporaryDirectory(prefix="stolovaya-rest-ipc-") as work:
            folder = Path(work).resolve()
            session = folder / "session"
            session.touch()
            log = folder / "1c.log"
            print("Запускаю сеанс 1С. Дождитесь меню в этом окне.", flush=True)
            process = subprocess.Popen([
                str(CLIENT), "ENTERPRISE", "/F", str(BASE), "/N", args.user,
                "/C", f"СтоловаяREST={folder}", "/Out", str(log),
                "/DisableStartupDialogs", "/DisableStartupMessages",
            ])
            try:
                server.bridge = Bridge(folder, process)
                server.bridge.wait_for("ready", 40)
                print(f"REST 1С ({args.user}): http://127.0.0.1:{server.server_port}{PREFIX}/",
                      flush=True)
                if args.console:
                    from threading import Thread
                    from client import menu
                    worker = Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    try:
                        menu(server.server_port)
                    finally:
                        server.shutdown()
                        worker.join()
                else:
                    server.serve_forever()
            except (KeyboardInterrupt, EOFError):
                pass
            except (RuntimeError, TimeoutError) as exc:
                detail = log.read_text(encoding="utf-8-sig") if log.exists() else ""
                raise SystemExit(f"{exc}. {detail}") from exc
            finally:
                session.unlink(missing_ok=True)
                try:
                    process.wait(timeout=7)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=5)


if __name__ == "__main__":
    main()
