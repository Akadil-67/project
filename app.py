from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from datetime import datetime, timedelta
import json
import sqlite3
import statistics
import random


ROOT = Path(__file__).parent
PUBLIC = ROOT / "public"
DB_PATH = ROOT / "fintech.db"


def dict_rows(cursor, rows):
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in rows]


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = connect()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS Users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            birth_date TEXT NOT NULL,
            region TEXT NOT NULL,
            phone TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('Client', 'Developer'))
        );

        CREATE TABLE IF NOT EXISTS CreditProducts (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            product_name TEXT NOT NULL,
            annual_rate REAL NOT NULL,
            commission_rate REAL NOT NULL,
            min_score INTEGER NOT NULL,
            UNIQUE(category, product_name)
        );

        CREATE TABLE IF NOT EXISTS Applications (
            application_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES Users(user_id),
            product_id INTEGER NOT NULL REFERENCES CreditProducts(product_id),
            requested_amount REAL NOT NULL,
            approved_limit REAL DEFAULT 0,
            credit_score INTEGER NOT NULL,
            ip_risk_level TEXT NOT NULL CHECK(ip_risk_level IN ('low', 'medium', 'high')),
            status TEXT NOT NULL CHECK(status IN ('New', 'Validated', 'Approved', 'Rejected')),
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES Users(user_id),
            FOREIGN KEY(product_id) REFERENCES CreditProducts(product_id)
        );

        CREATE TABLE IF NOT EXISTS TransactionLogs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id TEXT NOT NULL REFERENCES Applications(application_id),
            operation_type TEXT NOT NULL,
            commission_amount REAL NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_payloads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id TEXT NOT NULL UNIQUE REFERENCES Applications(application_id),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_app_credit_score ON Applications(credit_score);
        CREATE INDEX IF NOT EXISTS idx_app_created_at ON Applications(created_at);
        CREATE INDEX IF NOT EXISTS idx_audit_bki_score
            ON audit_payloads(json_extract(payload_json, '$.scoring_results.bki_history.score_value'));
        """
    )

    if cur.execute("SELECT COUNT(*) FROM Users").fetchone()[0] == 0:
        products = [
            ("Consumer", "Fast Micro Loan", 38.5, 0.025, 580),
            ("Business", "SME Working Capital", 29.9, 0.018, 650),
            ("Education", "Student Boost", 18.0, 0.012, 600),
            ("Auto", "Auto Light", 24.5, 0.020, 620),
        ]
        cur.executemany(
            "INSERT INTO CreditProducts(category, product_name, annual_rate, commission_rate, min_score) VALUES (?, ?, ?, ?, ?)",
            products,
        )

        users = [
            ("cli_1001", "Aigerim Saken", "1996-04-15", "Almaty", "+77010001001", "Client"),
            ("cli_1002", "Dias Omar", "1989-11-03", "Astana", "+77010001002", "Client"),
            ("cli_1003", "Madina Aral", "1978-08-19", "Shymkent", "+77010001003", "Client"),
            ("cli_1004", "Erlan Bektas", "2001-01-29", "Karaganda", "+77010001004", "Client"),
            ("dev_2001", "API Partner Team", "1990-06-01", "Remote", "+77010002001", "Developer"),
        ]
        cur.executemany(
            "INSERT INTO Users(external_id, full_name, birth_date, region, phone, role) VALUES (?, ?, ?, ?, ?, ?)",
            users,
        )

        now = datetime.now()
        random.seed(42)
        regions = ["Almaty", "Astana", "Shymkent", "Karaganda"]
        statuses = ["New", "Validated", "Approved", "Rejected"]
        app_rows = []
        for i in range(1, 37):
            user_id = ((i - 1) % 4) + 1
            product_id = ((i - 1) % 4) + 1
            score = random.randint(510, 790)
            amount = random.choice([120000, 180000, 240000, 320000, 450000, 620000, 850000])
            if i in (9, 22, 31):
                amount *= 2.6
            created = now - timedelta(days=random.randint(0, 80), hours=random.randint(0, 23))
            status = statuses[i % len(statuses)]
            approved_limit = round(amount * (0.75 if status == "Approved" else 0), 2)
            risk = random.choices(["low", "medium", "high"], weights=[65, 25, 10])[0]
            app_rows.append(
                (
                    f"app_{9900 + i}",
                    user_id,
                    product_id,
                    amount,
                    approved_limit,
                    score,
                    risk,
                    status,
                    created.isoformat(timespec="seconds"),
                )
            )
        cur.executemany(
            """
            INSERT INTO Applications(application_id, user_id, product_id, requested_amount, approved_limit,
                                     credit_score, ip_risk_level, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            app_rows,
        )

        for row in app_rows:
            payload = {
                "application_id": row[0],
                "scoring_results": {
                    "bki_history": {
                        "score_value": row[5],
                        "active_debts_count": random.randint(0, 5),
                    },
                    "antifraud_flags": {
                        "device_match": row[6] != "high",
                        "ip_risk_level": row[6],
                    },
                },
            }
            cur.execute(
                "INSERT INTO audit_payloads(application_id, payload_json, created_at) VALUES (?, ?, ?)",
                (row[0], json.dumps(payload), row[8]),
            )

        approved = cur.execute(
            """
            SELECT a.application_id, a.requested_amount, p.commission_rate, a.created_at
            FROM Applications a JOIN CreditProducts p ON p.product_id = a.product_id
            WHERE a.status = 'Approved'
            """
        ).fetchall()
        for app in approved:
            commission = round(app["requested_amount"] * app["commission_rate"], 2)
            cur.execute(
                """
                INSERT INTO TransactionLogs(application_id, operation_type, commission_amount, message, created_at)
                VALUES (?, 'CommissionWriteOff', ?, 'Auto-seeded approved application commission', ?)
                """,
                (app["application_id"], commission, app["created_at"]),
            )

    conn.commit()
    conn.close()


def age_from_birth_date(value):
    birth = datetime.fromisoformat(value)
    today = datetime.now()
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def approve_application(application_id):
    conn = connect()
    try:
        cur = conn.cursor()
        app = cur.execute(
            """
            SELECT a.*, u.birth_date, p.commission_rate, p.min_score
            FROM Applications a
            JOIN Users u ON u.user_id = a.user_id
            JOIN CreditProducts p ON p.product_id = a.product_id
            WHERE a.application_id = ?
            """,
            (application_id,),
        ).fetchone()
        if not app:
            return None, "Application not found"
        age = age_from_birth_date(app["birth_date"])
        age_multiplier = 0.55 if age < 25 else 0.75 if age < 45 else 0.65
        score_multiplier = min(max((app["credit_score"] - 500) / 300, 0.35), 1.0)
        approved_limit = round(app["requested_amount"] * age_multiplier * score_multiplier, 2)
        commission = round(approved_limit * app["commission_rate"], 2)
        now = datetime.now().isoformat(timespec="seconds")
        cur.execute(
            "UPDATE Applications SET status = 'Approved', approved_limit = ? WHERE application_id = ?",
            (approved_limit, application_id),
        )
        cur.execute(
            """
            INSERT INTO TransactionLogs(application_id, operation_type, commission_amount, message, created_at)
            VALUES (?, 'CommissionWriteOff', ?, ?, ?)
            """,
            (application_id, commission, f"Approved via sp_ApproveApplication simulation; client_age={age}", now),
        )
        conn.commit()
        return {"approved_limit": approved_limit, "commission_amount": commission, "client_age": age}, None
    finally:
        conn.close()


def api_summary():
    conn = connect()
    cur = conn.cursor()
    totals = cur.execute(
        """
        SELECT
          COUNT(*) applications,
          SUM(CASE WHEN status='Approved' THEN approved_limit ELSE 0 END) issued_total,
          AVG(credit_score) avg_score,
          SUM(CASE WHEN ip_risk_level='high' THEN 1 ELSE 0 END) high_risk_count
        FROM Applications
        """
    ).fetchone()
    recent = cur.execute(
        """
        SELECT a.application_id, u.full_name, u.region, p.category, a.requested_amount,
               a.approved_limit, a.credit_score, a.ip_risk_level, a.status, a.created_at
        FROM Applications a
        JOIN Users u ON u.user_id = a.user_id
        JOIN CreditProducts p ON p.product_id = a.product_id
        ORDER BY a.created_at DESC
        LIMIT 12
        """
    ).fetchall()
    products = cur.execute(
        """
        SELECT p.product_id, p.category, p.product_name, p.annual_rate, p.commission_rate, p.min_score,
               COUNT(a.application_id) applications,
               COALESCE(SUM(CASE WHEN a.status='Approved' THEN a.approved_limit END), 0) issued_total
        FROM CreditProducts p
        LEFT JOIN Applications a ON a.product_id = p.product_id
        GROUP BY p.product_id
        ORDER BY issued_total DESC
        """
    ).fetchall()
    conn.close()
    return {
        "totals": dict(totals),
        "recent_applications": [dict(row) for row in recent],
        "products": [dict(row) for row in products],
    }


def api_analytics():
    conn = connect()
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT a.application_id, u.region, a.requested_amount, a.created_at, a.status
        FROM Applications a JOIN Users u ON u.user_id = a.user_id
        """
    ).fetchall()
    by_region = {}
    for row in rows:
        by_region.setdefault(row["region"], []).append(row)
    anomalies = []
    for region, region_rows in by_region.items():
        amounts = [r["requested_amount"] for r in region_rows]
        avg = statistics.mean(amounts)
        stdev = statistics.pstdev(amounts) or 1
        for row in region_rows:
            z_score = (row["requested_amount"] - avg) / stdev
            if z_score >= 1.35:
                anomalies.append(
                    {
                        "application_id": row["application_id"],
                        "region": region,
                        "requested_amount": row["requested_amount"],
                        "region_average": round(avg, 2),
                        "std_deviation": round(stdev, 2),
                        "z_score": round(z_score, 2),
                    }
                )
    hourly = cur.execute(
        """
        SELECT strftime('%H:00', created_at) hour, COUNT(*) count
        FROM Applications
        GROUP BY hour
        ORDER BY hour
        """
    ).fetchall()
    rejection = cur.execute(
        """
        SELECT date(created_at) day,
               ROUND(100.0 * SUM(CASE WHEN status='Rejected' THEN 1 ELSE 0 END) / COUNT(*), 1) rejection_rate
        FROM Applications
        GROUP BY day
        ORDER BY day
        LIMIT 14
        """
    ).fetchall()
    conn.close()
    return {
        "anomalies": sorted(anomalies, key=lambda item: item["z_score"], reverse=True),
        "hourly_applications": [dict(row) for row in hourly],
        "rejection_rate": [dict(row) for row in rejection],
    }


def api_profile():
    conn = connect()
    cur = conn.cursor()
    indexed_plan = cur.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM Applications WHERE credit_score BETWEEN 700 AND 850"
    ).fetchall()
    non_indexed_plan = cur.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM Applications WHERE ip_risk_level = 'low'"
    ).fetchall()
    sql_query = """
    SELECT p.category, SUM(a.approved_limit) AS issued_total
    FROM CreditProducts p
    JOIN Applications a ON a.product_id = p.product_id
    WHERE a.status = 'Approved'
      AND substr(a.created_at, 1, 4) = strftime('%Y', 'now')
    GROUP BY p.category
    HAVING SUM(a.approved_limit) > (
      SELECT AVG(product_total)
      FROM (
        SELECT COALESCE(SUM(a2.approved_limit), 0) AS product_total
        FROM CreditProducts p2
        LEFT JOIN Applications a2
          ON a2.product_id = p2.product_id
         AND a2.status = 'Approved'
         AND substr(a2.created_at, 1, 4) = strftime('%Y', 'now')
        GROUP BY p2.product_id
      )
    );
    """
    above_average = cur.execute(sql_query).fetchall()
    conn.close()
    return {
        "indexed_plan": [dict(row) for row in indexed_plan],
        "non_indexed_plan": [dict(row) for row in non_indexed_plan],
        "above_average_categories": [dict(row) for row in above_average],
        "range_algorithm": "credit_score BETWEEN 700 AND 850 uses idx_app_credit_score as a B-tree range scan: O(log n + k). ip_risk_level has no index, so SQLite performs a table scan: O(n).",
        "sql_query": sql_query.strip(),
    }


def api_profile_search(query):
    min_score = int(query.get("min_score", [700])[0])
    max_score = int(query.get("max_score", [850])[0])
    ip_risk_level = query.get("ip_risk_level", ["low"])[0]

    if min_score > max_score:
        min_score, max_score = max_score, min_score
    if ip_risk_level not in {"low", "medium", "high"}:
        ip_risk_level = "low"

    conn = connect()
    cur = conn.cursor()
    score_plan = cur.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM Applications WHERE credit_score BETWEEN ? AND ?",
        (min_score, max_score),
    ).fetchall()
    risk_plan = cur.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM Applications WHERE ip_risk_level = ?",
        (ip_risk_level,),
    ).fetchall()
    score_results = cur.execute(
        """
        SELECT a.application_id, u.full_name, u.region, a.requested_amount,
               a.credit_score, a.ip_risk_level, a.status, a.created_at
        FROM Applications a
        JOIN Users u ON u.user_id = a.user_id
        WHERE a.credit_score BETWEEN ? AND ?
        ORDER BY a.credit_score DESC, a.created_at DESC
        LIMIT 20
        """,
        (min_score, max_score),
    ).fetchall()
    risk_results = cur.execute(
        """
        SELECT a.application_id, u.full_name, u.region, a.requested_amount,
               a.credit_score, a.ip_risk_level, a.status, a.created_at
        FROM Applications a
        JOIN Users u ON u.user_id = a.user_id
        WHERE a.ip_risk_level = ?
        ORDER BY a.created_at DESC
        LIMIT 20
        """,
        (ip_risk_level,),
    ).fetchall()
    conn.close()

    return {
        "filters": {
            "min_score": min_score,
            "max_score": max_score,
            "ip_risk_level": ip_risk_level,
        },
        "score_plan": [dict(row) for row in score_plan],
        "risk_plan": [dict(row) for row in risk_plan],
        "score_results": [dict(row) for row in score_results],
        "risk_results": [dict(row) for row in risk_results],
        "algorithm": "credit_score range search uses idx_app_credit_score B-tree index. ip_risk_level has no index, so SQLite scans the full Applications table.",
    }


def api_application_search(query):
    application_id = query.get("application_id", [""])[0].strip()
    if not application_id:
        return {"error": "application_id is required"}, 400

    conn = connect()
    cur = conn.cursor()
    plan = cur.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM Applications WHERE application_id = ?",
        (application_id,),
    ).fetchall()
    application = cur.execute(
        """
        SELECT a.application_id, u.full_name, u.region, u.phone, p.category, p.product_name,
               a.requested_amount, a.approved_limit, a.credit_score, a.ip_risk_level,
               a.status, a.created_at
        FROM Applications a
        JOIN Users u ON u.user_id = a.user_id
        JOIN CreditProducts p ON p.product_id = a.product_id
        WHERE a.application_id = ?
        """,
        (application_id,),
    ).fetchone()
    logs = cur.execute(
        """
        SELECT operation_type, commission_amount, message, created_at
        FROM TransactionLogs
        WHERE application_id = ?
        ORDER BY created_at DESC
        """,
        (application_id,),
    ).fetchall()
    audit = cur.execute(
        "SELECT payload_json, created_at FROM audit_payloads WHERE application_id = ?",
        (application_id,),
    ).fetchone()
    conn.close()

    return {
        "application_id": application_id,
        "plan": [dict(row) for row in plan],
        "application": dict(application) if application else None,
        "logs": [dict(row) for row in logs],
        "audit": {
            "payload": json.loads(audit["payload_json"]),
            "created_at": audit["created_at"],
        } if audit else None,
    }, 200


def api_audit(application_id=None):
    conn = connect()
    cur = conn.cursor()
    if application_id:
        rows = cur.execute(
            "SELECT application_id, payload_json, created_at FROM audit_payloads WHERE application_id = ?",
            (application_id,),
        ).fetchall()
    else:
        rows = cur.execute(
            "SELECT application_id, payload_json, created_at FROM audit_payloads ORDER BY created_at DESC LIMIT 8"
        ).fetchall()
    conn.close()
    return [
        {
            "application_id": row["application_id"],
            "payload": json.loads(row["payload_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/summary":
            self.send_json(api_summary())
        elif parsed.path == "/api/analytics":
            self.send_json(api_analytics())
        elif parsed.path == "/api/profile":
            self.send_json(api_profile())
        elif parsed.path == "/api/profile/search":
            self.send_json(api_profile_search(query))
        elif parsed.path == "/api/applications/search":
            payload, status = api_application_search(query)
            self.send_json(payload, status)
        elif parsed.path == "/api/audit":
            self.send_json(api_audit(query.get("application_id", [None])[0]))
        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/applications":
            data = self.read_json()
            try:
                response = create_application(data)
                self.send_json(response, 201)
            except Exception as exc:
                self.send_json({"error": str(exc)}, 400)
        elif parsed.path.startswith("/api/applications/") and parsed.path.endswith("/approve"):
            application_id = parsed.path.split("/")[3]
            result, error = approve_application(application_id)
            if error:
                self.send_json({"error": error}, 404)
            else:
                self.send_json(result)
        else:
            self.send_json({"error": "Not found"}, 404)


def create_application(data):
    required = ["full_name", "birth_date", "region", "phone", "product_id", "requested_amount", "credit_score", "ip_risk_level"]
    missing = [field for field in required if not data.get(field)]
    if missing:
        raise ValueError(f"Missing fields: {', '.join(missing)}")

    conn = connect()
    try:
        cur = conn.cursor()
        external_id = f"cli_{random.randint(3000, 9999)}_{int(datetime.now().timestamp())}"
        cur.execute(
            "INSERT INTO Users(external_id, full_name, birth_date, region, phone, role) VALUES (?, ?, ?, ?, ?, 'Client')",
            (external_id, data["full_name"], data["birth_date"], data["region"], data["phone"]),
        )
        user_id = cur.lastrowid
        application_id = f"app_{int(datetime.now().timestamp())}"
        created_at = datetime.now().isoformat(timespec="seconds")
        product = cur.execute("SELECT min_score FROM CreditProducts WHERE product_id = ?", (data["product_id"],)).fetchone()
        status = "Validated" if int(data["credit_score"]) >= product["min_score"] else "Rejected"
        cur.execute(
            """
            INSERT INTO Applications(application_id, user_id, product_id, requested_amount, credit_score,
                                     ip_risk_level, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                application_id,
                user_id,
                int(data["product_id"]),
                float(data["requested_amount"]),
                int(data["credit_score"]),
                data["ip_risk_level"],
                status,
                created_at,
            ),
        )
        payload = {
            "application_id": application_id,
            "scoring_results": {
                "bki_history": {
                    "score_value": int(data["credit_score"]),
                    "active_debts_count": int(data.get("active_debts_count", 0)),
                },
                "antifraud_flags": {
                    "device_match": bool(data.get("device_match", True)),
                    "ip_risk_level": data["ip_risk_level"],
                },
            },
        }
        cur.execute(
            "INSERT INTO audit_payloads(application_id, payload_json, created_at) VALUES (?, ?, ?)",
            (application_id, json.dumps(payload), created_at),
        )
        conn.commit()
        return {"application_id": application_id, "status": status}
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("FinTech platform running at http://127.0.0.1:8000")
    server.serve_forever()
