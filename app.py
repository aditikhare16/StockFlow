import os
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import Flask, request, jsonify, g
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, event

# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------
# Quick start: uses SQLite for convenience. To use Postgres, set:
#   export DATABASE_URL="postgresql+psycopg2://postgres:password@localhost:5432/stockflow"
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///stockflow.db")

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# -----------------------------------------------------------------------------
# Models (minimal subset to support endpoints)
# -----------------------------------------------------------------------------
class Company(db.Model):
    __tablename__ = "companies"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, unique=True, nullable=False)


class Warehouse(db.Model):
    __tablename__ = "warehouses"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String, nullable=False)
    address = db.Column(db.String)
    __table_args__ = (db.UniqueConstraint("company_id", "name", name="uq_warehouse_company_name"),)


class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String, nullable=False)
    sku = db.Column(db.String, nullable=False)
    price = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    product_type = db.Column(db.String, nullable=False, default="standard")  # 'standard' | 'bundle'
    description = db.Column(db.String)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Case-insensitive uniqueness simulated by storing normalized upper SKU + uniqueness on (company_id, sku_upper)
    sku_upper = db.Column(db.String, nullable=False)
    __table_args__ = (db.UniqueConstraint("company_id", "sku_upper", name="uq_product_company_sku_upper"),)


@event.listens_for(Product, "before_insert")
def normalize_sku_before_insert(mapper, connect, target):
    target.sku_upper = (target.sku or "").strip().upper()


@event.listens_for(Product, "before_update")
def normalize_sku_before_update(mapper, connect, target):
    target.sku_upper = (target.sku or "").strip().upper()


class Inventory(db.Model):
    __tablename__ = "inventory"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False)
    quantity = db.Column(db.Numeric(14, 3), nullable=False, default=0)
    reorder_point = db.Column(db.Numeric(14, 3))
    __table_args__ = (db.UniqueConstraint("company_id", "product_id", "warehouse_id", name="uq_inventory_company_product_wh"),)


class InventoryMovement(db.Model):
    __tablename__ = "inventory_movements"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False)
    change_qty = db.Column(db.Numeric(14, 3), nullable=False)
    reason = db.Column(db.String, nullable=False)  # 'sale','purchase','transfer','adjustment'
    related_id = db.Column(db.Integer)  # e.g. order id
    occurred_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Supplier(db.Model):
    __tablename__ = "suppliers"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String, nullable=False)
    contact_email = db.Column(db.String)
    phone = db.Column(db.String)
    lead_time_days = db.Column(db.Integer, default=7)


class ProductSupplier(db.Model):
    __tablename__ = "product_suppliers"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False)
    supplier_sku = db.Column(db.String)
    last_cost = db.Column(db.Numeric(12, 2))
    lead_time_days = db.Column(db.Integer)
    is_primary = db.Column(db.Boolean, nullable=False, default=False)
    __table_args__ = (db.UniqueConstraint("company_id", "product_id", "supplier_id", name="uq_product_supplier"),)


class SalesOrder(db.Model):
    __tablename__ = "sales_orders"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    order_number = db.Column(db.String, nullable=False)
    customer_name = db.Column(db.String)
    ordered_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("company_id", "order_number", name="uq_company_order_number"),)


class SalesOrderItem(db.Model):
    __tablename__ = "sales_order_items"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    sales_order_id = db.Column(db.Integer, db.ForeignKey("sales_orders.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity = db.Column(db.Numeric(14, 3), nullable=False)
    unit_price = db.Column(db.Numeric(12, 2), nullable=False)


class ProductThreshold(db.Model):
    __tablename__ = "product_thresholds"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    threshold = db.Column(db.Numeric(14, 3), nullable=False)
    days_sales_window = db.Column(db.Integer, nullable=False, default=30)


class IdempotencyKey(db.Model):
    __tablename__ = "idempotency_keys"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    key = db.Column(db.String, nullable=False)
    response_json = db.Column(db.JSON, nullable=False)
    status_code = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("company_id", "key", name="uq_company_idem_key"),)


# -----------------------------------------------------------------------------
# Helpers / Mock auth
# -----------------------------------------------------------------------------
def require_company_access(f):
    # For demo: read X-Company-ID header to scope the request.
    def wrapper(*args, **kwargs):
        company_id = request.headers.get("X-Company-ID")
        if "company_id" in kwargs and kwargs["company_id"] is not None:
            # path parameter present
            company_id = kwargs["company_id"]
        if not company_id:
            return jsonify({"error": "missing_company_scope"}), 400
        g.company_id = int(company_id)
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper


def parse_decimal(value, field_name):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field_name} invalid decimal")
    return d


# -----------------------------------------------------------------------------
# Part 1: Fixed create_product endpoint
# -----------------------------------------------------------------------------
@app.post("/api/products")
@require_company_access
def create_product():
    data = request.get_json(silent=True) or {}
    idem_key = request.headers.get("Idempotency-Key")

    # Minimal validation
    required = ["name", "sku", "price"]
    missing = [k for k in required if not data.get(k)]
    if missing:
        return jsonify({"error": "validation_error", "details": {"missing": missing}}), 400

    name = str(data["name"]).strip()
    sku = str(data["sku"]).strip()
    try:
        price = parse_decimal(data["price"], "price")
        if price < 0:
            return jsonify({"error": "validation_error", "details": {"price": "must_be_non_negative"}}), 400
    except ValueError as e:
        return jsonify({"error": "validation_error", "details": {"price": "invalid_decimal"}}), 400

    initial_quantity = data.get("initial_quantity", 0)
    try:
        initial_quantity = int(initial_quantity)
        if initial_quantity < 0:
            return jsonify({"error": "validation_error", "details": {"initial_quantity": "must_be_non_negative"}}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "validation_error", "details": {"initial_quantity": "invalid_integer"}}), 400

    warehouse_id = data.get("warehouse_id")

    # Idempotency: return previous response if seen
    if idem_key:
        existing = IdempotencyKey.query.filter_by(company_id=g.company_id, key=idem_key).first()
        if existing:
            return jsonify(existing.response_json), existing.status_code

    # Atomic transaction
    try:
        # SKU uniqueness (case-insensitive) enforced by sku_upper unique constraint
        product = Product(
            company_id=g.company_id,
            name=name,
            sku=sku,
            price=price,
            description=data.get("description", None),
            is_active=True,
        )
        db.session.add(product)
        db.session.flush()  # get product.id

        if warehouse_id is not None:
            wh = Warehouse.query.filter_by(id=warehouse_id, company_id=g.company_id).first()
            if not wh:
                db.session.rollback()
                return jsonify({"error": "validation_error", "details": {"warehouse_id": "not_found_or_not_in_company"}}), 400

            inv = Inventory(
                company_id=g.company_id,
                product_id=product.id,
                warehouse_id=wh.id,
                quantity=Decimal(initial_quantity),
            )
            db.session.add(inv)

        db.session.commit()

        resp = {"message": "Product created", "product_id": product.id}
        status = 201

        if idem_key:
            rec = IdempotencyKey(company_id=g.company_id, key=idem_key, response_json=resp, status_code=status)
            db.session.add(rec)
            db.session.commit()

        return jsonify(resp), status

    except Exception as e:
        db.session.rollback()
        # Likely uniqueness violation or other integrity error
        # Return conflict if duplicate SKU
        exists = Product.query.filter(
            Product.company_id == g.company_id,
            Product.sku_upper == sku.strip().upper()
        ).first()
        if exists:
            return jsonify({"error": "conflict", "message": "SKU already exists"}), 409
        return jsonify({"error": "server_error"}), 500


# -----------------------------------------------------------------------------
# Part 3: Low-stock alerts endpoint
# -----------------------------------------------------------------------------
@app.get("/api/companies/<int:company_id>/alerts/low-stock")
@require_company_access
def low_stock_alerts(company_id: int):
    default_days = int(request.args.get("default_days", 30))
    now = datetime.utcnow()
    since = now - timedelta(days=default_days)

    # Sales per product over the window (company-wide)
    sales_sq = (
        db.session.query(
            SalesOrderItem.product_id.label("product_id"),
            func.sum(SalesOrderItem.quantity).label("qty_total"),
        )
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.sales_order_id)
        .filter(
            SalesOrder.company_id == company_id,
            SalesOrderItem.company_id == company_id,
            SalesOrder.ordered_at >= since,
        )
        .group_by(SalesOrderItem.product_id)
        .subquery()
    )

    # Product thresholds (per product); fallback to inventory.reorder_point or 0
    thresholds_sq = (
        db.session.query(
            ProductThreshold.product_id.label("product_id"),
            func.max(ProductThreshold.threshold).label("threshold"),
            func.max(ProductThreshold.days_sales_window).label("days_window"),
        )
        .filter(ProductThreshold.company_id == company_id)
        .group_by(ProductThreshold.product_id)
        .subquery()
    )

    # Join inventory (per warehouse), products, warehouses, thresholds, and sales
    q = (
        db.session.query(
            Inventory.product_id,
            Product.name.label("product_name"),
            Product.sku,
            Inventory.warehouse_id,
            Warehouse.name.label("warehouse_name"),
            Inventory.quantity.label("current_stock"),
            func.coalesce(thresholds_sq.c.threshold, Inventory.reorder_point, func.cast(0, db.Numeric)).label("threshold"),
            func.coalesce(thresholds_sq.c.days_window, func.cast(default_days, db.Integer)).label("days_window"),
            sales_sq.c.qty_total.label("sales_qty_window"),
        )
        .join(Product, (Product.id == Inventory.product_id) & (Product.company_id == company_id))
        .join(Warehouse, (Warehouse.id == Inventory.warehouse_id) & (Warehouse.company_id == company_id))
        .outerjoin(thresholds_sq, thresholds_sq.c.product_id == Inventory.product_id)
        .outerjoin(sales_sq, sales_sq.c.product_id == Inventory.product_id)
        .filter(Inventory.company_id == company_id)
        .filter(sales_sq.c.qty_total.isnot(None))  # only with recent sales
    )

    rows = q.all()
    alerts = []
    for r in rows:
        current_stock = float(r.current_stock or 0)
        threshold = float(r.threshold or 0)
        if current_stock <= threshold:
            sales_qty = float(r.sales_qty_window or 0)
            days_window = int(r.days_window or default_days)
            avg_daily = (sales_qty / days_window) if days_window > 0 else 0.0
            if avg_daily <= 0:
                continue
            days_until = int(current_stock / avg_daily) if avg_daily > 0 else None

            # Supplier: prefer primary
            supplier = (
                db.session.query(Supplier.id, Supplier.name, Supplier.contact_email)
                .join(ProductSupplier, ProductSupplier.supplier_id == Supplier.id)
                .filter(
                    ProductSupplier.company_id == company_id,
                    ProductSupplier.product_id == r.product_id,
                    ProductSupplier.is_primary.is_(True),
                )
                .first()
            )
            if not supplier:
                supplier = (
                    db.session.query(Supplier.id, Supplier.name, Supplier.contact_email)
                    .join(ProductSupplier, ProductSupplier.supplier_id == Supplier.id)
                    .filter(
                        ProductSupplier.company_id == company_id,
                        ProductSupplier.product_id == r.product_id,
                    )
                    .first()
                )

            alerts.append(
                {
                    "product_id": r.product_id,
                    "product_name": r.product_name,
                    "sku": r.sku,
                    "warehouse_id": r.warehouse_id,
                    "warehouse_name": r.warehouse_name,
                    "current_stock": round(current_stock, 3),
                    "threshold": round(threshold, 3),
                    "days_until_stockout": days_until,
                    "supplier": {
                        "id": supplier.id if supplier else None,
                        "name": supplier.name if supplier else None,
                        "contact_email": supplier.contact_email if supplier else None,
                    },
                }
            )

    return jsonify({"alerts": alerts, "total_alerts": len(alerts)}), 200


# -----------------------------------------------------------------------------
# Utilities: quick seed to help you test fast
# -----------------------------------------------------------------------------
@app.post("/seed")
def seed():
    """
    Creates a demo company, warehouse, supplier if they don't exist.
    Returns their IDs to use in requests.
    """
    company = Company.query.filter_by(name="DemoCo").first()
    if not company:
        company = Company(name="DemoCo")
        db.session.add(company)
        db.session.commit()

    warehouse = Warehouse.query.filter_by(company_id=company.id, name="Main Warehouse").first()
    if not warehouse:
        warehouse = Warehouse(company_id=company.id, name="Main Warehouse", address="123 Street")
        db.session.add(warehouse)
        db.session.commit()

    supplier = Supplier.query.filter_by(company_id=company.id, name="Supplier Corp").first()
    if not supplier:
        supplier = Supplier(company_id=company.id, name="Supplier Corp", contact_email="orders@supplier.com", lead_time_days=7)
        db.session.add(supplier)
        db.session.commit()

    return jsonify(
        {
            "company_id": company.id,
            "warehouse_id": warehouse.id,
            "supplier_id": supplier.id,
            "note": "Use X-Company-ID header with company_id in your requests.",
        }
    ), 200


# -----------------------------------------------------------------------------
# App startup
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    # Create tables if they don't exist
    with app.app_context():
        db.create_all()

    # Print quick test cheatsheet
    print("\nQuick start:")
    print("1) Seed demo data (company, warehouse, supplier):")
    print('   curl -X POST http://127.0.0.1:5000/seed\n')
    print("2) Create a product (no inventory yet):")
    print('   curl -X POST http://127.0.0.1:5000/api/products \\')
    print('     -H "Content-Type: application/json" -H "X-Company-ID: 1" -H "Idempotency-Key: key-1" \\')
    print('     -d \'{"name":"Widget A","sku":"wid-001","price":"12.50"}\'\n')
    print("3) Create a product with initial inventory at your warehouse (replace warehouse_id from /seed):")
    print('   curl -X POST http://127.0.0.1:5000/api/products \\')
    print('     -H "Content-Type: application/json" -H "X-Company-ID: 1" -H "Idempotency-Key: key-2" \\')
    print('     -d \'{"name":"Widget B","sku":"wid-002","price":"9.99","warehouse_id":1,"initial_quantity":50}\'\n')
    print("4) Create sales + thresholds in DB (manually) so low-stock alerts can trigger, e.g.:")
    print("   - Insert sales_orders and sales_order_items in the last 30 days for product_id returned above.")
    print("   - Insert product_thresholds with threshold above current stock.")
    print("5) Get low-stock alerts:")
    print('   curl "http://127.0.0.1:5000/api/companies/1/alerts/low-stock?default_days=30"\n')

    app.run(host="127.0.0.1", port=5000, debug=True)
