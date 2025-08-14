
# StockFlow Inventory Management Backend

## Overview

StockFlow is a B2B inventory management platform backend that allows small businesses to track products across multiple warehouses, manage supplier relationships, and receive low‑stock alerts based on recent sales and thresholds.

This Flask + SQLAlchemy backend implements:
- Product creation with inventory assignment
- A normalized database schema supporting multi-warehouse inventory, sales tracking, and suppliers
- An API endpoint to fetch low-stock alerts with supplier info



## Requirements

- Python 3.10+
- SQLite (default) or PostgreSQL
- pip (Python package manager)


## Setup Instructions

### 1. Clone or download the project

Create a folder and place `app.py` and supporting files there.

### 2. Create and activate a virtual environment

```bash
python -m venv venv              # create virtual environment
# Windows
.\venv\Scripts\activate         # activate venv on Windows
# macOS/Linux
source venv/bin/activate        # activate venv on macOS/Linux
```

### 3. Install dependencies

```bash
pip install flask flask_sqlalchemy python-dotenv
```

If using PostgreSQL, also install:

```bash
pip install psycopg2-binary
```

Set your `DATABASE_URL` environment variable accordingly. By default, SQLite `stockflow.db` will be used.

### 4. Run the app

```bash
python app.py
```

This will create the database tables if not exist and start the Flask development server on `http://127.0.0.1:5000`.

***

## Usage

### Seed demo data

Populate a sample company, warehouse, and supplier to test APIs:

```bash
curl -X POST http://127.0.0.1:5000/seed
```

### Create a product (without inventory)

```bash
curl -X POST http://127.0.0.1:5000/api/products \
  -H "Content-Type: application/json" \
  -H "X-Company-ID: 1" \
  -H "Idempotency-Key: key-1" \
  -d '{"name":"Widget A","sku":"wid-001","price":"12.50"}'
```

### Create a product with initial inventory in a warehouse

Replace `warehouse_id` according to `/seed` response:

```bash
curl -X POST http://127.0.0.1:5000/api/products \
  -H "Content-Type: application/json" \
  -H "X-Company-ID: 1" \
  -H "Idempotency-Key: key-2" \
  -d '{"name":"Widget B","sku":"wid-002","price":"9.99","warehouse_id":1,"initial_quantity":50}'
```

### Seed sales and thresholds in Python (to enable low-stock alerts)

Start Python shell (with virtualenv activated):

```python
from app import app, db, SalesOrder, SalesOrderItem, ProductThreshold
from datetime import datetime

with app.app_context():
    so = SalesOrder(company_id=1, order_number="SO-001", customer_name="Test", ordered_at=datetime.utcnow())
    db.session.add(so)
    db.session.commit()

    pid = 1  # product id

    soi = SalesOrderItem(company_id=1, sales_order_id=so.id, product_id=pid, quantity=20, unit_price=12.5)
    db.session.add(soi)
    db.session.commit()

    th = ProductThreshold(company_id=1, product_id=pid, threshold=30, days_sales_window=30)
    db.session.add(th)
    db.session.commit()
```

### Get low-stock alerts

```bash
curl "http://127.0.0.1:5000/api/companies/1/alerts/low-stock"
```

Expected response: JSON alert objects for products with stock below threshold and recent sales.



## Project Structure

- `app.py`: Main Flask app and models, endpoints.
- Database tables modeled with SQLAlchemy.
- Uses Flask app context for safe DB operations.
- Designed for multi-tenant, multi-warehouse inventory management.



## Assumptions & Notes

- SKU uniqueness enforced per company.
- Recent sales window defaults to 30 days if not set.
- Bundles supported at product level but alert logic does not decompose bundles.
- Prices and quantities are decimal values.
- Idempotency key support for safe repeated API calls.
- Missing edge cases or business rules clarified or noted in code comments.
- SQLite used for demo; PostgreSQL recommended for production.



## Future Enhancements

- Add user authentication and authorization.
- Support bundle decomposition for accurate stock tracking.
- Add endpoints for purchases, returns, and inventory movements history.
- Implement frontend or API clients.
- Add detailed logging and monitoring for alerts.

