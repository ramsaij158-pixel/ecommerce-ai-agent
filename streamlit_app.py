"""Streamlit demonstration UI for the existing e-commerce management system."""
from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
STREAMLIT_DATABASE_URL = os.getenv("STREAMLIT_DATABASE_URL") or os.getenv("DATABASE_URL")
DEMO_DATABASE_URL = f"sqlite:///{BASE_DIR / 'streamlit_demo.db'}"

# Streamlit uses its own isolated database locally, and the shared PostgreSQL
# database when DATABASE_URL (or STREAMLIT_DATABASE_URL) is configured in cloud.
os.environ["DATABASE_URL"] = STREAMLIT_DATABASE_URL or DEMO_DATABASE_URL

import pandas as pd
import streamlit as st
from sqlalchemy.engine import make_url

from backend.config import settings
from backend.database.connection import SessionLocal, init_db
from backend.database.models import AdminUser, Customer, Inventory, Order, OrderItem, Product, Recommendation
from backend.llm.client import groq_client
from backend.scripts.load_kaggle_data import load_sample_data
from backend.services.agent_data_service import build_top_product_agent_input
from backend.services.auth_service import authenticate_admin, change_admin_password
from backend.services.analytics_service import AnalyticsService
from backend.services.customer_service import CustomerService
from backend.services.inventory_service import InventoryService
from backend.services.order_service import OrderService
from backend.services.product_service import ProductService
from backend.workflows.langgraph_workflow import WorkflowOrchestrator


st.set_page_config(
    page_title="E-commerce AI Command Center",
    page_icon="🛍️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp { background: #f6f8fc; }
    [data-testid="stSidebar"] { background: linear-gradient(180deg, #0f172a, #16243a); }
    [data-testid="stSidebar"] * { color: #e2e8f0; }
    [data-testid="stMetric"] {
        background: white; border: 1px solid #e2e8f0; border-radius: 14px;
        padding: 18px; box-shadow: 0 4px 18px rgba(15, 23, 42, .05);
    }
    div[data-testid="stDataFrame"] { border: 1px solid #e2e8f0; border-radius: 12px; }
    .hero {
        background: linear-gradient(135deg, #0f172a, #164e63); color: white;
        padding: 26px 30px; border-radius: 18px; margin-bottom: 22px;
    }
    .hero h1 { margin: 0; font-size: 2rem; }
    .hero p { color: #cbd5e1; margin: 7px 0 0; }
    .status-ok { color: #059669; font-weight: 700; }
    .status-warn { color: #d97706; font-weight: 700; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def bootstrap_database() -> bool:
    init_db()
    load_sample_data()
    return True


@contextmanager
def database_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def money(value: float) -> str:
    return f"${value:,.2f}"


def page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


def require_login() -> None:
    if st.session_state.get("authenticated"):
        with database_session() as db:
            admin = db.get(AdminUser, st.session_state.get("admin_id"))
            if (
                admin
                and admin.is_active
                and admin.token_version == st.session_state.get("admin_token_version")
            ):
                st.session_state["admin_email"] = admin.email
                return
        for key in ("authenticated", "admin_id", "admin_email", "admin_token_version"):
            st.session_state.pop(key, None)

    with database_session() as db:
        configured_admin = db.query(AdminUser).order_by(AdminUser.id).first()
        default_email = configured_admin.email if configured_admin else ""

    left, center, right = st.columns([1, 1.25, 1])
    with center:
        st.markdown("<div style='height:8vh'></div>", unsafe_allow_html=True)
        st.title("🛍️ E-commerce AI")
        st.caption("Secure administrator access")
        with st.form("login_form"):
            email = st.text_input("Email", value=default_email, key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            submitted = st.form_submit_button("Sign in", width="stretch", type="primary", key="login_submit")
        if submitted:
            with database_session() as db:
                admin = authenticate_admin(db, email, password)
                if admin:
                    st.session_state["authenticated"] = True
                    st.session_state["admin_id"] = admin.id
                    st.session_state["admin_email"] = admin.email
                    st.session_state["admin_token_version"] = admin.token_version
                    st.rerun()
            st.error("Invalid email or password")
        if configured_admin is None:
            st.warning("No administrator is configured. Run `python -m backend.scripts.configure_admin` in the terminal.")
    st.stop()


def render_dashboard(db) -> None:
    page_header("Operations Overview", "Live KPIs from the isolated demonstration database")
    orders = OrderService.get_all(db, 0, 500)
    products = ProductService.get_all(db, 0, 500)
    inventory = InventoryService.get_all(db, 0, 500)
    customers = CustomerService.get_all(db, 0, 500)
    total_sales = sum(order.total_amount or 0 for order in orders)
    low_stock = [item for item in inventory if item.quantity_on_hand < item.reorder_point]

    columns = st.columns(4)
    columns[0].metric("Total revenue", money(total_sales))
    columns[1].metric("Orders", len(orders))
    columns[2].metric("Products", len(products))
    columns[3].metric("Low-stock alerts", len(low_stock))

    st.subheader("Performance snapshot")
    chart_left, chart_right = st.columns([1.35, 1])
    with chart_left:
        revenue_rows = [
            {"date": order.order_date.date(), "revenue": order.total_amount or 0}
            for order in orders if order.order_date
        ]
        if revenue_rows:
            revenue_frame = pd.DataFrame(revenue_rows).groupby("date", as_index=False)["revenue"].sum().set_index("date")
            st.line_chart(
                revenue_frame,
                color="#06b6d4",
                alt="Recorded revenue over time for demonstration orders",
            )
        else:
            st.info("No sales history available yet.")
    with chart_right:
        product_map = {product.id: product.name for product in products}
        stock_frame = pd.DataFrame([
            {"product": product_map.get(item.product_id, str(item.product_id)), "stock": item.quantity_on_hand}
            for item in inventory
        ])
        if not stock_frame.empty:
            st.bar_chart(
                stock_frame.set_index("product"),
                color="#8b5cf6",
                alt="Current stock quantity for each product",
            )

    table_left, table_right = st.columns([1.3, 1])
    with table_left:
        st.subheader("Recent orders")
        st.dataframe([
            {
                "Order": order.order_number,
                "Date": order.order_date.strftime("%d %b %Y") if order.order_date else "—",
                "Amount": money(order.total_amount or 0),
                "Status": order.status,
            }
            for order in orders[:8]
        ], width="stretch", hide_index=True, alt="Eight most recent orders and fulfilment status")
    with table_right:
        st.subheader("Business health")
        st.metric("Customers", len(customers))
        st.metric("Average order value", money(total_sales / len(orders) if orders else 0))


def render_products(db) -> None:
    page_header("Product Management", "Search, add, update, and safely remove catalogue items")
    products = ProductService.get_all(db, 0, 500)
    categories = sorted({product.category for product in products if product.category})
    search_col, category_col = st.columns([2, 1])
    search = search_col.text_input("Search products", placeholder="Name or SKU")
    category = category_col.selectbox("Category", ["All", *categories])

    filtered = products
    if search:
        term = search.lower()
        filtered = [product for product in filtered if term in product.name.lower() or term in product.sku.lower()]
    if category != "All":
        filtered = [product for product in filtered if product.category == category]

    st.dataframe([
        {"ID": p.id, "SKU": p.sku, "Name": p.name, "Category": p.category, "Price": money(p.price), "Cost": money(p.cost)}
        for p in filtered
    ], width="stretch", hide_index=True, alt="Filtered product catalogue with prices and costs")

    add_tab, edit_tab = st.tabs(["➕ Add product", "✏️ Edit product"])
    with add_tab:
        with st.form("add_product_form"):
            c1, c2 = st.columns(2)
            sku = c1.text_input("SKU")
            name = c2.text_input("Product name")
            c3, c4, c5 = st.columns(3)
            product_category = c3.text_input("Category")
            price = c4.number_input("Price", min_value=0.0, step=1.0)
            cost = c5.number_input("Cost", min_value=0.0, step=1.0)
            description = st.text_area("Description")
            opening_stock = st.number_input("Opening stock", min_value=0, value=20)
            submitted = st.form_submit_button("Create product", type="primary")
        if submitted:
            if not sku.strip() or not name.strip() or not product_category.strip():
                st.error("SKU, name, and category are required.")
            elif ProductService.get_by_sku(db, sku.strip()):
                st.error("That SKU already exists.")
            else:
                product = ProductService.create(db, {
                    "sku": sku.strip(), "name": name.strip(), "category": product_category.strip(),
                    "price": price, "cost": cost, "description": description.strip(),
                })
                db.add(Inventory(product_id=product.id, quantity_on_hand=opening_stock, reorder_point=10, reorder_quantity=25, warehouse_location="A-01"))
                db.commit()
                st.success("Product created successfully.")
                st.rerun()

    with edit_tab:
        if not products:
            st.info("Create a product first.")
            return
        selected_id = st.selectbox("Select product", [product.id for product in products], format_func=lambda value: next(p.name for p in products if p.id == value))
        selected = ProductService.get_by_id(db, selected_id)
        with st.form("edit_product_form"):
            name = st.text_input("Name", value=selected.name)
            category = st.text_input("Category", value=selected.category)
            c1, c2 = st.columns(2)
            price = c1.number_input("Price", min_value=0.0, value=float(selected.price), step=1.0)
            cost = c2.number_input("Cost", min_value=0.0, value=float(selected.cost), step=1.0)
            save = st.form_submit_button("Save changes", type="primary")
        if save:
            ProductService.update(db, selected.id, {"name": name, "category": category, "price": price, "cost": cost})
            st.success("Product updated.")
            st.rerun()

        has_orders = db.query(OrderItem).filter(OrderItem.product_id == selected.id).first() is not None
        confirm = st.checkbox("I understand deletion cannot be undone", key=f"delete_product_{selected.id}")
        if st.button("Delete product", disabled=has_orders or not confirm, type="secondary"):
            inventory = InventoryService.get_by_product(db, selected.id)
            if inventory:
                db.delete(inventory)
                db.commit()
            ProductService.delete(db, selected.id)
            st.success("Product deleted.")
            st.rerun()
        if has_orders:
            st.caption("Products with order history are protected from deletion.")


def render_inventory(db) -> None:
    page_header("Inventory Control", "Monitor stock levels, edit thresholds, and replenish low-stock items")
    products = ProductService.get_all(db, 0, 500)
    product_map = {product.id: product for product in products}
    inventory = InventoryService.get_all(db, 0, 500)
    low_only = st.toggle("Show low stock only")
    visible = [item for item in inventory if not low_only or item.quantity_on_hand < item.reorder_point]

    st.dataframe([
        {
            "ID": item.id,
            "Product": product_map[item.product_id].name if item.product_id in product_map else item.product_id,
            "On hand": item.quantity_on_hand,
            "Reorder point": item.reorder_point,
            "Reorder quantity": item.reorder_quantity,
            "Location": item.warehouse_location,
            "Status": "LOW" if item.quantity_on_hand < item.reorder_point else "Healthy",
        }
        for item in visible
    ], width="stretch", hide_index=True, alt="Inventory quantities, reorder thresholds, and stock status")

    if not inventory:
        st.info("No inventory records available.")
        return
    selected_id = st.selectbox("Manage inventory item", [item.id for item in inventory], format_func=lambda value: product_map[InventoryService.get_by_id(db, value).product_id].name)
    selected = InventoryService.get_by_id(db, selected_id)
    action_col, info_col = st.columns([1, 3])
    if action_col.button("Reorder now", type="primary", width="stretch"):
        InventoryService.reorder(db, selected.id)
        st.success(f"Added {selected.reorder_quantity} units.")
        st.rerun()
    info_col.info(f"Current stock: {selected.quantity_on_hand} · Reorder quantity: {selected.reorder_quantity}")

    with st.form("inventory_edit_form"):
        c1, c2, c3 = st.columns(3)
        quantity = c1.number_input("Quantity on hand", min_value=0, value=selected.quantity_on_hand)
        reorder_point = c2.number_input("Reorder point", min_value=0, value=selected.reorder_point)
        reorder_quantity = c3.number_input("Reorder quantity", min_value=1, value=selected.reorder_quantity)
        location = st.text_input("Warehouse location", value=selected.warehouse_location or "")
        save = st.form_submit_button("Update inventory")
    if save:
        InventoryService.update_stock(db, selected.id, {
            "quantity_on_hand": quantity, "reorder_point": reorder_point,
            "reorder_quantity": reorder_quantity, "warehouse_location": location,
        })
        st.success("Inventory updated.")
        st.rerun()


def render_orders(db) -> None:
    page_header("Order Management", "Create orders and manage their fulfilment lifecycle")
    orders = OrderService.get_all(db, 0, 500)
    customers = CustomerService.get_all(db, 0, 500)
    products = ProductService.get_all(db, 0, 500)
    customer_map = {customer.id: customer.name for customer in customers}
    statuses = sorted({order.status for order in orders})
    status_filter = st.selectbox("Status filter", ["All", *statuses])
    visible = orders if status_filter == "All" else [order for order in orders if order.status == status_filter]
    st.dataframe([
        {
            "Order": order.order_number,
            "Customer": customer_map.get(order.customer_id, order.customer_id),
            "Date": order.order_date.strftime("%d %b %Y") if order.order_date else "—",
            "Amount": money(order.total_amount),
            "Status": order.status,
        }
        for order in visible
    ], width="stretch", hide_index=True, alt="Filtered orders with customer, amount, and fulfilment status")

    create_tab, status_tab = st.tabs(["➕ Create order", "🚚 Update status"])
    with create_tab:
        if not customers or not products:
            st.warning("At least one customer and product are required.")
        else:
            with st.form("create_order_form"):
                customer_id = st.selectbox("Customer", [c.id for c in customers], format_func=lambda value: customer_map[value])
                product_id = st.selectbox("Product", [p.id for p in products], format_func=lambda value: next(p.name for p in products if p.id == value))
                quantity = st.number_input("Quantity", min_value=1, value=1)
                status = st.selectbox("Initial status", ["pending", "completed", "shipped"])
                submit = st.form_submit_button("Create order", type="primary")
            if submit:
                product = ProductService.get_by_id(db, product_id)
                stock = InventoryService.get_by_product(db, product_id)
                if not stock or stock.quantity_on_hand < quantity:
                    st.error("Insufficient stock for this order.")
                else:
                    order = Order(
                        order_number=f"ORD-ST-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                        customer_id=customer_id,
                        order_date=datetime.utcnow(),
                        total_amount=round(product.price * quantity, 2),
                        status=status,
                    )
                    db.add(order)
                    db.flush()
                    db.add(OrderItem(order_id=order.id, product_id=product_id, quantity=quantity, unit_price=product.price))
                    stock.quantity_on_hand -= quantity
                    db.commit()
                    st.success(f"Order {order.order_number} created.")
                    st.rerun()

    with status_tab:
        if not orders:
            st.info("No orders available.")
        else:
            with st.form("order_status_form"):
                order_id = st.selectbox("Order", [o.id for o in orders], format_func=lambda value: next(o.order_number for o in orders if o.id == value))
                new_status = st.selectbox("New status", ["pending", "shipped", "completed", "refunded", "cancelled"])
                update = st.form_submit_button("Update status")
            if update:
                OrderService.set_status(db, order_id, new_status)
                st.success("Order status updated.")
                st.rerun()


def render_customers(db) -> None:
    page_header("Customer Management", "Review customer value and create records for new buyers")
    customers = CustomerService.get_all(db, 0, 500)
    st.dataframe([
        {"ID": c.id, "Name": c.name, "Email": c.email, "Segment": c.segment, "Lifetime value": money(c.lifetime_value or 0)}
        for c in customers
    ], width="stretch", hide_index=True, alt="Customer segments and recorded lifetime value")
    with st.form("create_customer_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Name")
        email = c2.text_input("Email")
        segment = st.selectbox("Segment", ["Standard", "Premium", "VIP", "At Risk"])
        submit = st.form_submit_button("Add customer", type="primary")
    if submit:
        if not name.strip() or not email.strip():
            st.error("Name and email are required.")
        elif db.query(Customer).filter(Customer.email == email.strip()).first():
            st.error("That email already exists.")
        else:
            CustomerService.create(db, {"name": name.strip(), "email": email.strip(), "segment": segment, "lifetime_value": 0})
            st.success("Customer created.")
            st.rerun()


def render_analytics(db) -> None:
    page_header("Sales Analytics & Reports", "Interactive performance views with downloadable report data")
    days = st.slider("Reporting period", min_value=7, max_value=365, value=30)
    revenue = AnalyticsService.revenue(db, days)
    product_data = AnalyticsService.product_performance(db, 20)
    customer_data = AnalyticsService.customer_analytics(db)
    c1, c2, c3 = st.columns(3)
    c1.metric("Revenue", money(revenue["total_revenue"]))
    c2.metric("Orders", revenue["order_count"])
    c3.metric("Average order", money(revenue["average_order_value"]))

    left, right = st.columns(2)
    with left:
        st.subheader("Top products")
        product_frame = pd.DataFrame(product_data)
        if not product_frame.empty:
            st.bar_chart(
                product_frame.set_index("name")[["revenue"]],
                color="#06b6d4",
                alt="Revenue contribution by top-selling product",
            )
            st.download_button("Download product report", product_frame.to_csv(index=False), "product-report.csv", "text/csv")
        else:
            st.info("No product sales available.")
    with right:
        st.subheader("Customer segments")
        segment_frame = pd.DataFrame(customer_data["segments"])
        if not segment_frame.empty:
            st.bar_chart(
                segment_frame.set_index("segment"),
                color="#8b5cf6",
                alt="Number of customers in each customer segment",
            )
            st.download_button("Download customer report", segment_frame.to_csv(index=False), "customer-report.csv", "text/csv")
        else:
            st.info("No customer data available.")


def local_ai_summary(db) -> str:
    orders = OrderService.get_all(db, 0, 500)
    inventory = InventoryService.get_all(db, 0, 500)
    sales = sum(order.total_amount or 0 for order in orders)
    low_stock = [item for item in inventory if item.quantity_on_hand < item.reorder_point]
    agent_input = build_top_product_agent_input(db)
    top_product = agent_input["top_product_name"] if agent_input else "No product has sales data yet"
    return (
        f"Current operations include {len(orders)} orders and {money(sales)} in recorded revenue. "
        f"Top product: {top_product}. Low-stock items requiring attention: {len(low_stock)}."
    )


def render_ai(db) -> None:
    page_header("AI Operations Center", "Demand forecasting, pricing optimization, and data-grounded assistance")
    if settings.GROQ_API_KEY:
        st.success(f"Groq configured · Model: {settings.GROQ_MODEL}")
    else:
        st.warning("Groq API key is unavailable. The project remains functional with clearly labelled local AI fallbacks.")

    analysis_tab, assistant_tab = st.tabs(["📈 Forecast & optimize", "🤖 AI assistant"])
    with analysis_tab:
        agent_input = build_top_product_agent_input(db)
        if not agent_input:
            st.info("Sales and inventory data are required before running the AI workflow.")
        elif st.button("Run AI operations analysis", type="primary", key="ai_run"):
            with st.spinner("Analyzing demand, inventory, and pricing..."):
                st.session_state["streamlit_ai_result"] = WorkflowOrchestrator().execute(agent_input)

        result = st.session_state.get("streamlit_ai_result")
        if result:
            st.subheader(result["executive_summary"])
            st.progress(float(result["confidence_score"]), text=f"Confidence: {result['confidence_score']:.0%}")
            c1, c2 = st.columns(2)
            c1.info(f"**Demand**\n\n{result['reasoning_high_demand']}")
            c2.info(f"**Inventory**\n\n{result['reasoning_low_inventory']}")
            c1.info(f"**Market trend**\n\n{result['reasoning_market_trend']}")
            c2.info(f"**Revenue impact**\n\n{result['reasoning_revenue_impact']}")
            if st.button("Save recommendation"):
                db.add(Recommendation(
                    workflow_run_id=f"streamlit-{uuid.uuid4()}",
                    executive_summary=result["executive_summary"],
                    reasoning_high_demand=result["reasoning_high_demand"],
                    reasoning_low_inventory=result["reasoning_low_inventory"],
                    reasoning_market_trend=result["reasoning_market_trend"],
                    reasoning_revenue_impact=result["reasoning_revenue_impact"],
                    confidence_score=result["confidence_score"],
                    approval_status="pending",
                ))
                db.commit()
                st.success("Recommendation saved for review.")

    with assistant_tab:
        with st.form("assistant_form"):
            question = st.text_input("Ask about sales, stock, or pricing", value="What needs attention today?")
            ask = st.form_submit_button("Ask assistant", type="primary")
        if ask:
            context = local_ai_summary(db)
            if settings.GROQ_API_KEY:
                try:
                    answer = groq_client.complete_text([
                        {"role": "system", "content": "You are a concise e-commerce operations analyst. Use only the provided live context."},
                        {"role": "user", "content": f"Question: {question}\nContext: {context}"},
                    ])
                    source = "Groq"
                except Exception as exc:
                    answer = context
                    source = f"Local fallback (Groq unavailable: {exc})"
            else:
                answer = context
                source = "Local fallback"
            st.session_state["assistant_answer"] = (answer, source)
        if "assistant_answer" in st.session_state:
            answer, source = st.session_state["assistant_answer"]
            st.markdown(f"**{source}**")
            st.write(answer)


def render_settings(db) -> None:
    page_header("Settings", "Manage your administrator account and local runtime")
    admin = db.get(AdminUser, st.session_state.get("admin_id"))
    st.subheader("Administrator account")
    st.text_input("Admin email", value=admin.email if admin else "", disabled=True)
    with st.form("change_password_form"):
        current_password = st.text_input("Current password", type="password", key="settings_current_password")
        new_password = st.text_input(
            "New password",
            type="password",
            help="Use at least 12 characters and store it in a password manager.",
            key="settings_new_password",
        )
        confirm_password = st.text_input(
            "Confirm new password",
            type="password",
            key="settings_confirm_password",
        )
        change_password_submitted = st.form_submit_button(
            "Change password",
            type="primary",
            key="settings_change_password",
        )
    if change_password_submitted:
        if len(new_password) < 12:
            st.error("New password must contain at least 12 characters.")
        elif new_password != confirm_password:
            st.error("New password and confirmation do not match.")
        elif admin is None or not change_admin_password(db, admin, current_password, new_password):
            st.error("Current password is incorrect.")
        else:
            db.commit()
            db.refresh(admin)
            st.session_state["admin_token_version"] = admin.token_version
            st.success("Password changed successfully. Use the new password for both dashboards.")

    st.subheader("Runtime configuration")
    safe_database_url = make_url(settings.DATABASE_URL).render_as_string(hide_password=True)
    st.text_input("Database", value=safe_database_url, disabled=True)
    st.text_input("AI model", value=settings.GROQ_MODEL, disabled=True)
    st.info(
        "Local runs use `streamlit_demo.db` by default. Cloud runs use the shared PostgreSQL database supplied "
        "through `DATABASE_URL` or `STREAMLIT_DATABASE_URL`."
    )


def main() -> None:
    bootstrap_database()
    require_login()

    with st.sidebar:
        st.title("🛍️ E-commerce AI")
        st.caption("Management Command Center")
        st.divider()
        navigation = st.radio(
            "Navigation",
            ["Dashboard", "Products", "Inventory", "Orders", "Customers", "Analytics", "AI Center", "Settings"],
            label_visibility="collapsed",
            key="navigation",
        )
        st.divider()
        database_label = "SQLite demo mode" if not STREAMLIT_DATABASE_URL else "Shared cloud database"
        st.caption(f"🟢 {database_label}")
        st.caption(f"Signed in as {st.session_state.get('admin_email')}")
        if st.button("Log out", width="stretch", key="logout"):
            st.session_state.clear()
            st.rerun()

    with database_session() as db:
        pages = {
            "Dashboard": render_dashboard,
            "Products": render_products,
            "Inventory": render_inventory,
            "Orders": render_orders,
            "Customers": render_customers,
            "Analytics": render_analytics,
            "AI Center": render_ai,
        }
        if navigation == "Settings":
            render_settings(db)
        else:
            pages[navigation](db)


if __name__ == "__main__":
    main()
