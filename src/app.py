# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""
JAVA1KIND™ Digital Creator Business Dashboard
Product ID: J1K-DCB-010
Version: 2.0.0

Flask Web Application — full analytics engine integration.
"""

import csv
import io
import os
import secrets
import sys
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from flask import (
    Flask, Blueprint, render_template, request,
    redirect, url_for, flash, jsonify, Response
)
from flask_login import (
    LoginManager, UserMixin, login_required,
    login_user, logout_user, current_user
)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash

from core.dashboard_engine import (
    GumroadImporter,
    DashboardAnalytics,
    DashboardStore,
    Expense as EngineExpense,
    SaleRecord as EngineSaleRecord,
)

# ─── App & extensions ─────────────────────────────────────────────────────────

DATA_DIR = os.environ.get("DATA_DIR", str(Path.home() / ".java1kind" / "dcb"))
Path(DATA_DIR).mkdir(parents=True, exist_ok=True)

app = Flask(__name__, template_folder="templates")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", secrets.token_hex(32))
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", f"sqlite:///{DATA_DIR}/app.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["WTF_CSRF_TIME_LIMIT"] = None
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload cap

db = SQLAlchemy(app)
csrf = CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "auth.login"

_importer = GumroadImporter()
_analytics = DashboardAnalytics()

# ─── Models ───────────────────────────────────────────────────────────────────

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(200), unique=True, nullable=False)
    password_hash = db.Column(db.String(500), nullable=False)
    is_admin = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class DigitalProduct(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    platform = db.Column(db.String(100), default="")
    price = db.Column(db.Numeric(precision=12, scale=2), default=0.0)
    total_sales = db.Column(db.Integer, default=0)
    revenue = db.Column(db.Numeric(precision=12, scale=2), default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SaleRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ext_id = db.Column(db.String(100), default="")        # engine id (dedup key)
    marketplace = db.Column(db.String(50), default="")
    product_name = db.Column(db.String(200), default="")
    platform = db.Column(db.String(100), default="")       # kept for compat
    amount = db.Column(db.Numeric(precision=12, scale=2), nullable=False, default=0)
    fee = db.Column(db.Numeric(10, 2), default=0)
    net = db.Column(db.Numeric(10, 2), default=0)
    buyer_email = db.Column(db.String(200), default="")
    buyer_country = db.Column(db.String(100), default="")
    referral_source = db.Column(db.String(200), default="")
    sale_date = db.Column(db.String(20), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ImportJob(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    platform = db.Column(db.String(100), default="")
    status = db.Column(db.String(50), default="complete")
    records_imported = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ExpenseRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    description = db.Column(db.String(300), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(100), default="general")
    expense_date = db.Column(db.String(20), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _db_records_as_engine(records) -> list[EngineSaleRecord]:
    """Convert DB SaleRecord rows to engine SaleRecord dataclass instances."""
    out = []
    for r in records:
        out.append(EngineSaleRecord(
            id=r.ext_id or str(r.id),
            marketplace=r.marketplace or r.platform or "unknown",
            product_name=r.product_name or "",
            sale_date=r.sale_date or "",
            gross_amount=str(r.amount or "0.00"),
            marketplace_fee=str(r.fee or "0.00"),
            refunded_amount="0.00",
            buyer_country=r.buyer_country or "",
            referral_source=r.referral_source or "",
        ))
    return out


def _persist_engine_records(engine_records: list[EngineSaleRecord], marketplace: str) -> int:
    """Save engine SaleRecord list to DB; skip duplicates by ext_id. Returns count saved."""
    existing_ids = {
        r.ext_id for r in SaleRecord.query.with_entities(SaleRecord.ext_id).all()
    }
    saved = 0
    for er in engine_records:
        if er.id in existing_ids:
            continue
        net_val = er.net_amount  # property on engine dataclass
        row = SaleRecord(
            ext_id=er.id,
            marketplace=marketplace,
            product_name=er.product_name,
            platform=marketplace,
            amount=er.gross_amount,
            fee=er.marketplace_fee,
            net=str(net_val),
            buyer_country=er.buyer_country,
            referral_source=er.referral_source,
            sale_date=er.sale_date,
        )
        db.session.add(row)
        saved += 1
    if saved:
        db.session.commit()
    return saved


def _safe_next(target: str | None) -> str:
    """Only allow local redirect targets (blocks open-redirect via ?next=)."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("main.dashboard")


def _csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _get_csv_content() -> tuple[str | None, str | None]:
    """Return (csv_content, error). Accepts file upload or pasted text."""
    f = request.files.get("csv_file")
    if f and f.filename:
        try:
            content = f.read().decode("utf-8-sig")
            return content, None
        except Exception as e:
            return None, "Could not decode uploaded file as UTF-8 CSV."
    text = (request.form.get("csv_text") or "").strip()
    if text:
        return text, None
    return None, "Provide a CSV file upload or paste CSV text."


# ─── Auth blueprint ───────────────────────────────────────────────────────────

auth = Blueprint("auth", __name__)


@auth.route("/setup", methods=["GET", "POST"])
def setup():
    if User.query.first():
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        password = request.form.get("password") or ""
        if not name or "@" not in email or len(password) < 8:
            flash("Name, a valid email, and a password of at least 8 characters are required.", "error")
            return render_template("setup.html"), 400
        u = User(name=name, email=email)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        login_user(u)
        flash("Account created. Welcome!", "success")
        return redirect(url_for("main.dashboard"))
    return render_template("setup.html")


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if not User.query.first():
        return redirect(url_for("auth.setup"))
    if request.method == "POST":
        u = User.query.filter_by(email=request.form["email"]).first()
        if u and u.check_password(request.form["password"]):
            login_user(u)
            return redirect(_safe_next(request.args.get("next")))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@auth.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


# ─── Main blueprint ───────────────────────────────────────────────────────────

main = Blueprint("main", __name__)


@main.route("/")
@login_required
def dashboard():
    all_records = SaleRecord.query.order_by(SaleRecord.sale_date.desc()).all()
    engine_recs = _db_records_as_engine(all_records)

    if engine_recs:
        summary = _analytics.revenue_summary(engine_recs)
        top5 = _analytics.top_products(engine_recs, n=5)
        mkt = _analytics.by_marketplace(engine_recs)
    else:
        summary = {
            "total_gross": "0.00", "total_net_revenue": "0.00",
            "total_marketplace_fees": "0.00", "total_refunded": "0.00",
            "sale_count": 0, "average_sale": "0.00",
        }
        top5 = []
        mkt = {}

    return render_template(
        "dashboard.html",
        summary=summary,
        top5=top5,
        marketplace=mkt,
        total_records=len(all_records),
    )


@main.route("/analytics")
@login_required
def analytics():
    all_records = SaleRecord.query.order_by(SaleRecord.sale_date.desc()).all()
    engine_recs = _db_records_as_engine(all_records)

    if engine_recs:
        summary = _analytics.revenue_summary(engine_recs)
        by_product = _analytics.by_product(engine_recs)
        monthly = _analytics.monthly_trend(engine_recs)
        top5 = _analytics.top_products(engine_recs, n=5)
        mkt = _analytics.by_marketplace(engine_recs)
    else:
        summary = {
            "total_gross": "0.00", "total_net_revenue": "0.00",
            "total_marketplace_fees": "0.00", "total_refunded": "0.00",
            "sale_count": 0, "average_sale": "0.00",
        }
        by_product, monthly, top5, mkt = [], [], [], {}

    return render_template(
        "analytics.html",
        summary=summary,
        by_product=by_product,
        monthly=monthly,
        top5=top5,
        marketplace=mkt,
    )


@main.route("/sales")
@login_required
def sales():
    page = request.args.get("page", 1, type=int)
    per_page = 50
    pagination = SaleRecord.query.order_by(
        SaleRecord.sale_date.desc(), SaleRecord.created_at.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    return render_template("sales.html", pagination=pagination)


@main.route("/import")
@login_required
def import_page():
    recent = ImportJob.query.order_by(ImportJob.created_at.desc()).limit(10).all()
    return render_template("import.html", recent=recent)


@main.route("/import/gumroad", methods=["POST"])
@login_required
def import_gumroad():
    content, err = _get_csv_content()
    if err:
        return jsonify({"ok": False, "error": err}), 400

    try:
        engine_recs = _importer.import_csv(content, marketplace="gumroad")
    except Exception as e:
        return jsonify({"ok": False, "error": "Could not parse that CSV."}), 400

    if not engine_recs:
        return jsonify({"ok": False, "error": "CSV parsed but returned 0 records. Check column names."}), 400

    saved = _persist_engine_records(engine_recs, "gumroad")

    job = ImportJob(platform="gumroad", status="complete", records_imported=saved)
    db.session.add(job)
    db.session.commit()

    total_gross = sum(Decimal(r.gross_amount) for r in engine_recs)
    return jsonify({
        "ok": True,
        "imported": saved,
        "parsed": len(engine_recs),
        "total_revenue": f"${total_gross:.2f}",
    })


@main.route("/import/payhip", methods=["POST"])
@login_required
def import_payhip():
    content, err = _get_csv_content()
    if err:
        return jsonify({"ok": False, "error": err}), 400

    try:
        engine_recs = _importer.import_payhip_csv(content)
    except Exception as e:
        return jsonify({"ok": False, "error": "Could not parse that CSV."}), 400

    if not engine_recs:
        return jsonify({"ok": False, "error": "CSV parsed but returned 0 records. Check column names."}), 400

    saved = _persist_engine_records(engine_recs, "payhip")

    job = ImportJob(platform="payhip", status="complete", records_imported=saved)
    db.session.add(job)
    db.session.commit()

    total_gross = sum(Decimal(r.gross_amount) for r in engine_recs)
    return jsonify({
        "ok": True,
        "imported": saved,
        "parsed": len(engine_recs),
        "total_revenue": f"${total_gross:.2f}",
    })


@main.route("/expenses", methods=["GET", "POST"])
@login_required
def expenses():
    if request.method == "POST":
        try:
            amount = Decimal(request.form["amount"])
            if amount <= 0:
                raise ValueError("Expense amount must be greater than 0.")
            exp = ExpenseRecord(
                description=request.form["description"].strip(),
                amount=amount,
                category=request.form.get("category", "general"),
                expense_date=request.form.get("expense_date", ""),
            )
            db.session.add(exp)
            db.session.commit()
            flash("Expense added.", "success")
        except Exception as e:
            flash("Error adding expense: check the description and a positive amount.", "error")
        return redirect(url_for("main.expenses"))

    items = ExpenseRecord.query.order_by(ExpenseRecord.created_at.desc()).all()
    total = sum(float(e.amount) for e in items)
    return render_template("expenses.html", items=items, total=total)


@main.route("/reports")
@login_required
def reports():
    all_records = SaleRecord.query.order_by(SaleRecord.sale_date.desc()).all()
    engine_recs = _db_records_as_engine(all_records)

    db_expenses = ExpenseRecord.query.all()
    engine_expenses = [
        EngineExpense(
            id=str(e.id),
            description=e.description,
            amount=str(e.amount),
            category=e.category,
            date=e.expense_date,
        )
        for e in db_expenses
    ]

    if engine_recs:
        summary = _analytics.revenue_summary(engine_recs)
        profit = _analytics.calculate_net_profit(engine_recs, engine_expenses)
    else:
        summary = {
            "total_gross": "0.00", "total_net_revenue": "0.00",
            "total_marketplace_fees": "0.00", "total_refunded": "0.00",
            "sale_count": 0, "average_sale": "0.00",
        }
        profit = {
            "net_revenue": "0.00", "total_expenses": "0.00",
            "net_profit": "0.00", "profit_margin_pct": "0.00",
        }

    # Break-even from query params (form submission)
    be_result = None
    be_error = None
    fixed_costs = request.args.get("fixed_costs", "")
    avg_sale = request.args.get("avg_sale", "")
    if fixed_costs and avg_sale:
        try:
            be_result = _analytics.break_even_analysis(fixed_costs, avg_sale)
            if "error" in be_result:
                be_error = be_result["error"]
                be_result = None
        except Exception as e:
            be_error = str(e)

    return render_template(
        "reports.html",
        summary=summary,
        profit=profit,
        be_result=be_result,
        be_error=be_error,
        fixed_costs=fixed_costs,
        avg_sale=avg_sale,
    )


@main.route("/api/analytics")
@login_required
def api_analytics():
    all_records = SaleRecord.query.order_by(SaleRecord.sale_date.desc()).all()
    engine_recs = _db_records_as_engine(all_records)

    if not engine_recs:
        return jsonify({
            "summary": {"sale_count": 0},
            "by_product": [],
            "monthly_trend": [],
            "top_products": [],
            "by_marketplace": {},
        })

    return jsonify({
        "summary": _analytics.revenue_summary(engine_recs),
        "by_product": _analytics.by_product(engine_recs),
        "monthly_trend": _analytics.monthly_trend(engine_recs),
        "top_products": _analytics.top_products(engine_recs, n=5),
        "by_marketplace": _analytics.by_marketplace(engine_recs),
    })


@main.route("/export/csv")
@login_required
def export_csv():
    all_records = SaleRecord.query.order_by(SaleRecord.sale_date.desc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Date", "Marketplace", "Product", "Gross", "Fee", "Net", "Country", "Referral"])
    for r in all_records:
        writer.writerow([
            _csv_safe(r.ext_id or r.id),
            _csv_safe(r.sale_date),
            _csv_safe(r.marketplace),
            _csv_safe(r.product_name),
            r.amount,
            r.fee,
            r.net,
            _csv_safe(r.buyer_country),
            _csv_safe(r.referral_source),
        ])

    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=j1k-sales-{ts}.csv"},
    )


# ─── App wiring ───────────────────────────────────────────────────────────────

app.register_blueprint(auth)
app.register_blueprint(main)


@app.before_request
def first_run_check():
    allowed = ["auth.setup", "auth.login", "static"]
    if request.endpoint and not any(request.endpoint.startswith(e) for e in allowed):
        if not User.query.first():
            return redirect(url_for("auth.setup"))


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", os.environ.get("FLASK_PORT", 5010)))
    host = os.environ.get("HOST", "127.0.0.1")
    print("JAVA1KIND™ Digital Creator Business Dashboard — J1K-DCB-010")
    print("Copyright © 2026 Devin B. Royal. All Rights Reserved.")
    print(f"Running at http://{host}:{port}")
    app.run(host=host, port=port, debug=os.environ.get("DEBUG", "").lower() == "true")

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
