from app import app, db, SalesOrder, SalesOrderItem, ProductThreshold
from datetime import datetime

with app.app_context():
    # Use a NEW order number every time you run this script
    order_number = f"SO-{int(datetime.now().timestamp())}"  # unique each time

    so = SalesOrder(company_id=1, order_number=order_number, customer_name="Test", ordered_at=datetime.utcnow())
    db.session.add(so)
    db.session.commit()

    # Use the product_id you created earlier (e.g., 1)
    pid = 1

    soi = SalesOrderItem(company_id=1, sales_order_id=so.id, product_id=pid, quantity=20, unit_price=12.5)
    db.session.add(soi)
    db.session.commit()

    th = ProductThreshold(company_id=1, product_id=pid, threshold=30, days_sales_window=30)
    db.session.add(th)
    db.session.commit()

    print("Seeding complete!")
