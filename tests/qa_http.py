"""Run the Step 9 loopback HTTP system checks and NFR-02 benchmark."""

from contextlib import contextmanager
from http.client import HTTPConnection
from http.cookies import SimpleCookie
from json import dumps, loads
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter_ns

from sqlalchemy import URL, select
from werkzeug.serving import WSGIRequestHandler, make_server

from backend.nexatech import create_app
from backend.nexatech.data.database import db
from backend.nexatech.data.models import Component, Quotation
from backend.nexatech.data.seed import seed_catalog


VALIDATE = "/api/configurations/validate?include_stock=1"
PRICE = "/api/configurations/price"
ISSUE = "/api/quotations"

DEMO_BUILD = {
    "cpu": "CPU-INTEL-12400",
    "motherboard": "MB-MSI-B660M-DDR4",
    "ram": "RAM-KINGSTON-DDR4-16",
    "storage": "SSD-CRUCIAL-MX500-1TB",
    "gpu": "GPU-ASUS-RTX4060",
    "psu": "PSU-CORSAIR-CX650",
}


class QuietRequests(WSGIRequestHandler):
    """Keep repeated benchmark requests out of the console transcript."""

    def log_request(self, code="-", size="-"):
        pass


@contextmanager
def live_server(config):
    app = create_app(config)
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=QuietRequests)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield app, server.server_port
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
        with app.app_context():
            db.engine.dispose()


def request(port, method, path, *, payload=None, raw=None, headers=None):
    request_headers = dict(headers or {})
    if payload is not None:
        raw = dumps(payload).encode()
        request_headers.setdefault("Content-Type", "application/json")
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    start = perf_counter_ns()
    try:
        connection.request(method, path, body=raw, headers=request_headers)
        response = connection.getresponse()
        body = response.read()
        elapsed_ms = (perf_counter_ns() - start) / 1_000_000
        return response.status, response.headers, body, elapsed_ms
    finally:
        connection.close()


def run_functional_checks(port):
    status, _, body, _ = request(port, "GET", "/api/components")
    assert status == 200
    catalog = loads(body)["components"]
    assert len(catalog) == 30
    ids = {part["sku"]: part["id"] for part in catalog}
    valid = {category: ids[sku] for category, sku in DEMO_BUILD.items()}
    cases = [
        ("missing_component", {key: value for key, value in valid.items() if key != "psu"}),
        ("socket_mismatch", valid | {"cpu": ids["CPU-AMD-7600"]}),
        ("unsupported_processor", valid | {"cpu": ids["CPU-INTEL-14600K"]}),
        ("ram_type_mismatch", valid | {"ram": ids["RAM-KINGSTON-DDR5-32"]}),
        ("ram_capacity_exceeded", valid | {
            "cpu": ids["CPU-AMD-7600"], "motherboard": ids["MB-ASROCK-A620M"],
            "ram": ids["RAM-CORSAIR-DDR5-128"],
        }),
        ("storage_interface_mismatch", valid | {
            "cpu": ids["CPU-AMD-7600"], "motherboard": ids["MB-ASROCK-A620M"],
            "ram": ids["RAM-KINGSTON-DDR5-32"], "storage": ids["SSD-TRANSCEND-430S-512GB"],
        }),
        ("insufficient_power", valid | {
            "cpu": ids["CPU-INTEL-14600K"], "motherboard": ids["MB-GIGABYTE-B760M"],
            "ram": ids["RAM-KINGSTON-DDR5-32"], "gpu": ids["GPU-GIGABYTE-RTX4080S"],
            "psu": ids["PSU-CORSAIR-CV450"],
        }),
        ("out_of_stock", valid | {"gpu": ids["GPU-SAPPHIRE-RX7800XT"]}),
    ]
    status, _, body, _ = request(port, "POST", VALIDATE, payload={"selections": valid})
    result = loads(body)
    assert status == 200 and result["valid"]
    assert result["power"] == {"estimated_watts": 287, "psu_capacity_watts": 650}
    for code, selections in cases:
        payload = {"selections": selections}
        code_status, _, body, _ = request(port, "POST", VALIDATE, payload=payload)
        check = loads(body)
        assert code_status == 200 and not check["valid"], code
        assert [entry["code"] for entry in check["errors"]] == [code]
        if code == "insufficient_power":
            assert check["power"] == {"estimated_watts": 559, "psu_capacity_watts": 450}
        for endpoint in (PRICE, ISSUE):
            refused, _, body, _ = request(port, "POST", endpoint, payload=payload)
            assert refused == 422 and loads(body)["errors"] == check["errors"], (endpoint, code)
    print("Functional HTTP: 30 components, valid 287 W build, eight validation failures blocked by both Program B endpoints.")
    return valid, cases[0][1]


def check_invalid_envelopes(port):
    invalid_requests = (
        (b'{"selections":', "application/json"),
        (b'{"selections":{}}', "text/plain"),
        (b'{"selections":[]}', "application/json"),
        (b'null', "application/json"),
    )
    for endpoint in (VALIDATE, PRICE, ISSUE):
        for content, content_type in invalid_requests:
            status, _, body, _ = request(
                port, "POST", endpoint, raw=content, headers={"Content-Type": content_type}
            )
            assert status == 400 and loads(body)["errors"][0]["code"] == "invalid_request"
        assert request(port, "GET", endpoint)[0] == 405
    print("Input review: 12 malformed/wrong-type requests returned 400 and three wrong-method requests returned 405.")


def measure(port, valid, incomplete, samples=60):
    for label, endpoint, selection, expected in (
        ("Validation, complete", VALIDATE, valid, 200),
        ("Validation, incomplete", VALIDATE, incomplete, 200),
        ("Pricing, complete", PRICE, valid, 200),
        ("Pricing, incomplete", PRICE, incomplete, 422),
    ):
        data = {"selections": selection}
        for _ in range(5):
            assert request(port, "POST", endpoint, payload=data)[0] == expected
        elapsed = []
        for _ in range(samples):
            status, _, body, ms = request(port, "POST", endpoint, payload=data)
            assert status == expected
            payload = loads(body)
            if endpoint == PRICE and expected == 200:
                assert payload["total_minor"] == 11_595_000
            elif selection is incomplete:
                assert payload["errors"][0]["code"] == "missing_component"
            else:
                assert payload["valid"]
            elapsed.append(ms)
        p95 = sorted(elapsed)[ceil(0.95 * samples) - 1]
        maximum = max(elapsed)
        print(f"{label:<24} n={samples:>2} median={median(elapsed):>8.2f} ms  p95={p95:>8.2f} ms  max={maximum:>8.2f} ms")
        assert maximum < 2_000, label


def issue_and_check_access(app, port, selections):
    with app.app_context():
        assert db.session.scalar(select(Quotation.id).limit(1)) is None
        cpu = db.session.get(Component, selections["cpu"])
        cpu.name = "<em>QA fixture</em>"
        db.session.commit()

    build = {"selections": selections, "total_minor": 1, "assembly_charge_minor": 0}
    status, _, body, _ = request(port, "POST", PRICE, payload=build)
    pricing = loads(body)
    assert status == 200 and pricing["assembly_charge_minor"] == 250_000
    assert pricing["subtotal_minor"] == 11_345_000 and pricing["total_minor"] == 11_595_000
    build["price_version"] = pricing["price_version"]
    status, headers, body, _ = request(port, "POST", ISSUE, payload=build)
    quote = loads(body)
    assert status == 201 and quote["pricing"]["total_minor"] == 11_595_000
    route = quote["quotation_url"]
    assert headers["Location"] == route
    raw_cookie = headers["Set-Cookie"]
    cookie = SimpleCookie(raw_cookie)["nexatech_quote_access"]
    assert cookie["path"] == route and cookie["httponly"] and cookie["samesite"] == "Strict"
    authorized = {"Cookie": f"{cookie.key}={cookie.value}"}

    status, cache, page, _ = request(port, "GET", route, headers=authorized)
    assert status == 200 and cache["Cache-Control"] == "private, no-store"
    assert b"&lt;em&gt;QA fixture&lt;/em&gt;" in page and b"<em>QA fixture</em>" not in page
    unauthorized = request(port, "GET", route)
    wrong_cookie = request(port, "GET", route, headers={"Cookie": f"{cookie.key}=" + ("A" * 43)})
    unknown = request(port, "GET", "/quotations/unknown")
    assert unauthorized[0] == wrong_cookie[0] == unknown[0] == 404
    assert unauthorized[2] == wrong_cookie[2] == unknown[2]
    print("Security HTTP: owner 200, anonymous/incorrect cookie 404, private no-store, scoped HttpOnly SameSite cookie, escaped catalog text, client-supplied totals ignored.")

    with app.app_context():
        connection = db.session.connection()
        assert connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        db.session.get(Component, selections["cpu"]).price_minor += 50_000
        db.session.commit()
    return route, authorized | {"Accept": "application/json"}, quote


def main():
    with TemporaryDirectory(prefix="nexatech-qa-") as directory:
        uri = URL.create("sqlite", database=str(Path(directory) / "qa.sqlite3"))
        config = {"SQLALCHEMY_DATABASE_URI": uri, "ASSEMBLY_CHARGE_MINOR": 250_000}
        with live_server(config) as (app, port):
            with app.app_context():
                assert seed_catalog() == (30, 30)
            valid, incomplete = run_functional_checks(port)
            check_invalid_envelopes(port)
            print("NFR-02 end-to-end localhost HTTP, one client, 5 warm-ups per scenario, limit 2,000 ms.")
            measure(port, valid, incomplete)
            route, authorized, quote = issue_and_check_access(app, port, valid)

        with live_server(config) as (_, restarted_port):
            status, _, body, _ = request(restarted_port, "GET", route, headers=authorized)
            assert status == 200 and loads(body) == quote
        print("Persistence HTTP: the identical saved quotation survived the catalog price change and Flask restart.")
        print("Step 9 live HTTP QA passed.")


if __name__ == "__main__":
    main()
