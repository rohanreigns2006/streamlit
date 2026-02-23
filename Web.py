import datetime
import json
import sqlite3
from collections import defaultdict

import pandas as pd
import streamlit as st

st.set_page_config(page_title="FoodFast Pro | Food Ordering Platform", page_icon="🍽️", layout="wide")

DB_PATH = "foodfast.db"
PROMO_CODES = {"SAVE10": 0.10, "WELCOME15": 0.15, "FOODFAST5": 0.05}
TAX_RATE = 0.08
DELIVERY_FEE = 3.99

SEED_MENU_ITEMS = [
    {
        "id": "m1",
        "name": "Margherita Pizza",
        "category": "Pizza",
        "price": 12.99,
        "description": "Classic pizza with fresh mozzarella, basil, and tomato sauce.",
        "rating": 4.7,
        "eta": "20-30 min",
        "is_active": 1,
    },
    {
        "id": "m2",
        "name": "Pepperoni Pizza",
        "category": "Pizza",
        "price": 14.99,
        "description": "Loaded with spicy pepperoni and premium mozzarella.",
        "rating": 4.8,
        "eta": "20-30 min",
        "is_active": 1,
    },
    {
        "id": "m3",
        "name": "Veggie Burger",
        "category": "Burger",
        "price": 9.49,
        "description": "Grilled veggie patty, lettuce, tomato, and house sauce.",
        "rating": 4.5,
        "eta": "15-25 min",
        "is_active": 1,
    },
    {
        "id": "m4",
        "name": "Chicken Alfredo Pasta",
        "category": "Pasta",
        "price": 13.99,
        "description": "Creamy alfredo sauce with grilled chicken and herbs.",
        "rating": 4.6,
        "eta": "20-35 min",
        "is_active": 1,
    },
    {
        "id": "m5",
        "name": "Chocolate Brownie",
        "category": "Dessert",
        "price": 5.49,
        "description": "Warm fudgy brownie served with chocolate drizzle.",
        "rating": 4.9,
        "eta": "10-15 min",
        "is_active": 1,
    },
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS menu_items (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            description TEXT,
            rating REAL,
            eta TEXT,
            is_active INTEGER DEFAULT 1
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE,
            customer TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL,
            latitude REAL,
            longitude REAL,
            payment_method TEXT,
            delivery_type TEXT,
            note TEXT,
            items_json TEXT,
            subtotal REAL,
            discount REAL,
            tax REAL,
            delivery REAL,
            total REAL,
            promo_code TEXT,
            eta TEXT,
            status TEXT,
            created_at TEXT
        )
        """
    )

    existing = cur.execute("SELECT COUNT(*) AS c FROM menu_items").fetchone()["c"]
    if existing == 0:
        for item in SEED_MENU_ITEMS:
            cur.execute(
                """
                INSERT INTO menu_items (id, name, category, price, description, rating, eta, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["name"],
                    item["category"],
                    item["price"],
                    item["description"],
                    item["rating"],
                    item["eta"],
                    item["is_active"],
                ),
            )

    conn.commit()
    conn.close()


def init_state() -> None:
    defaults = {
        "cart": defaultdict(int),
        "promo_code": "",
        "location": {"enabled": False, "latitude": None, "longitude": None},
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def fetch_menu(active_only: bool = True) -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    if active_only:
        rows = cur.execute("SELECT * FROM menu_items WHERE is_active = 1 ORDER BY category, name").fetchall()
    else:
        rows = cur.execute("SELECT * FROM menu_items ORDER BY category, name").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_item(item_id: str) -> dict | None:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def add_to_cart(item_id: str) -> None:
    st.session_state.cart[item_id] += 1


def remove_from_cart(item_id: str) -> None:
    if st.session_state.cart[item_id] > 0:
        st.session_state.cart[item_id] -= 1
    if st.session_state.cart[item_id] == 0:
        del st.session_state.cart[item_id]


def clear_cart() -> None:
    st.session_state.cart = defaultdict(int)
    st.session_state.promo_code = ""


def cart_calculations() -> dict:
    subtotal = 0.0
    for item_id, qty in st.session_state.cart.items():
        item = get_item(item_id)
        if item:
            subtotal += item["price"] * qty

    discount_rate = PROMO_CODES.get(st.session_state.promo_code.upper(), 0)
    discount = subtotal * discount_rate
    taxed_amount = subtotal - discount
    tax = taxed_amount * TAX_RATE
    delivery = DELIVERY_FEE if subtotal > 0 else 0.0
    total = taxed_amount + tax + delivery

    return {
        "subtotal": subtotal,
        "discount_rate": discount_rate,
        "discount": discount,
        "tax": tax,
        "delivery": delivery,
        "total": total,
    }


def save_order(order_payload: dict) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO orders (
            order_id, customer, phone, address, latitude, longitude,
            payment_method, delivery_type, note, items_json,
            subtotal, discount, tax, delivery, total, promo_code,
            eta, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            order_payload["order_id"],
            order_payload["customer"],
            order_payload["phone"],
            order_payload["address"],
            order_payload["latitude"],
            order_payload["longitude"],
            order_payload["payment_method"],
            order_payload["delivery_type"],
            order_payload["note"],
            json.dumps(order_payload["items"]),
            order_payload["subtotal"],
            order_payload["discount"],
            order_payload["tax"],
            order_payload["delivery"],
            order_payload["total"],
            order_payload["promo_code"],
            order_payload["eta"],
            order_payload["status"],
            order_payload["created_at"],
        ),
    )
    conn.commit()
    conn.close()


def fetch_orders() -> list[dict]:
    conn = get_conn()
    cur = conn.cursor()
    rows = cur.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    conn.close()
    data = []
    for row in rows:
        item = dict(row)
        item["items"] = json.loads(item["items_json"]) if item["items_json"] else {}
        data.append(item)
    return data


def update_order_status(order_id: str, status: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE orders SET status = ? WHERE order_id = ?", (status, order_id))
    conn.commit()
    conn.close()


def render_customer_page() -> None:
    st.header("👤 Customer Portal")

    menu_tab, cart_tab, checkout_tab, tracking_tab = st.tabs(["🍕 Menu", "🛒 Cart", "💳 Checkout", "📍 Tracking"])

    with menu_tab:
        st.subheader("Explore Menu")
        menu_items = fetch_menu(active_only=True)
        categories = ["All"] + sorted({item["category"] for item in menu_items})
        selected = st.selectbox("Category", categories)
        search_query = st.text_input("Search dish").strip().lower()

        filtered_items = [
            item
            for item in menu_items
            if (selected == "All" or item["category"] == selected)
            and (search_query in item["name"].lower() or search_query in item["description"].lower())
        ]

        cols = st.columns(2)
        for index, item in enumerate(filtered_items):
            with cols[index % 2]:
                with st.container(border=True):
                    st.markdown(f"### {item['name']}")
                    st.caption(f"{item['category']} • ⭐ {item['rating']} • ETA {item['eta']}")
                    st.write(item["description"])
                    st.markdown(f"**${item['price']:.2f}**")
                    st.button("Add to Cart", key=f"add_{item['id']}", on_click=add_to_cart, args=(item["id"],))

        if not filtered_items:
            st.info("No menu items found.")

    with cart_tab:
        st.subheader("Your Cart")
        if not st.session_state.cart:
            st.info("Your cart is empty.")
        else:
            for item_id, qty in list(st.session_state.cart.items()):
                item = get_item(item_id)
                if not item:
                    continue
                row = st.columns([3, 1.5, 1, 1])
                row[0].markdown(f"**{item['name']}**")
                row[1].write(f"${item['price']:.2f} x {qty}")
                row[2].button("➖", key=f"minus_{item_id}", on_click=remove_from_cart, args=(item_id,))
                row[3].button("➕", key=f"plus_{item_id}", on_click=add_to_cart, args=(item_id,))

            st.divider()
            p_col, c_col = st.columns([2, 1])
            with p_col:
                st.session_state.promo_code = st.text_input(
                    "Promo code", value=st.session_state.promo_code, placeholder="SAVE10"
                )
            with c_col:
                st.write("")
                st.button("Clear cart", type="secondary", on_click=clear_cart)

            totals = cart_calculations()
            st.write(f"Subtotal: ${totals['subtotal']:.2f}")
            st.write(f"Discount: -${totals['discount']:.2f}")
            st.write(f"Tax: ${totals['tax']:.2f}")
            st.write(f"Delivery: ${totals['delivery']:.2f}")
            st.markdown(f"## Total: ${totals['total']:.2f}")

    with checkout_tab:
        st.subheader("Checkout & Location Sharing")
        if not st.session_state.cart:
            st.info("Please add items before checkout.")
        else:
            with st.form("checkout_form"):
                c1, c2 = st.columns(2)
                full_name = c1.text_input("Full name")
                phone = c2.text_input("Phone")
                address = st.text_area("Delivery address")

                c3, c4 = st.columns(2)
                payment_method = c3.selectbox("Payment", ["Cash on Delivery", "Card", "UPI"])
                delivery_type = c4.radio("Delivery type", ["Standard", "Priority"], horizontal=True)

                st.markdown("**Location Sharing (optional but recommended)**")
                share_location = st.checkbox("Share delivery location")
                lat = st.number_input("Latitude", value=0.0, format="%.6f") if share_location else None
                lon = st.number_input("Longitude", value=0.0, format="%.6f") if share_location else None
                note = st.text_area("Order note")

                place_order = st.form_submit_button("Place Order", type="primary")

            if place_order:
                if not full_name or not phone or not address:
                    st.error("Please fill required details.")
                else:
                    totals = cart_calculations()
                    order_id = f"FF-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}"
                    eta = "20-35 min" if delivery_type == "Priority" else "35-50 min"
                    payload = {
                        "order_id": order_id,
                        "customer": full_name,
                        "phone": phone,
                        "address": address,
                        "latitude": lat if share_location else None,
                        "longitude": lon if share_location else None,
                        "payment_method": payment_method,
                        "delivery_type": delivery_type,
                        "note": note,
                        "items": dict(st.session_state.cart),
                        "subtotal": totals["subtotal"],
                        "discount": totals["discount"],
                        "tax": totals["tax"],
                        "delivery": totals["delivery"],
                        "total": totals["total"],
                        "promo_code": st.session_state.promo_code,
                        "eta": eta,
                        "status": "Confirmed",
                        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                    save_order(payload)
                    clear_cart()
                    st.success(f"Order {order_id} placed successfully.")

                    if share_location and lat is not None and lon is not None:
                        st.map(pd.DataFrame({"lat": [lat], "lon": [lon]}))

    with tracking_tab:
        st.subheader("Track Your Orders")
        orders = fetch_orders()
        if not orders:
            st.info("No orders found.")
        else:
            selected_order = st.selectbox("Select order", [o["order_id"] for o in orders])
            order = next(o for o in orders if o["order_id"] == selected_order)
            stages = ["Confirmed", "Preparing", "Out for Delivery", "Delivered"]
            progress = (stages.index(order["status"]) + 1) / len(stages) if order["status"] in stages else 0.25
            st.write(f"Status: **{order['status']}**")
            st.progress(progress)
            st.write(f"ETA: {order['eta']}")
            st.write(f"Address: {order['address']}")
            if order["latitude"] is not None and order["longitude"] is not None:
                st.map(pd.DataFrame({"lat": [order["latitude"]], "lon": [order["longitude"]]}))


def render_admin_page() -> None:
    st.header("🛠️ Admin Portal")
    st.caption("Manage menu items, orders, and statuses with database-backed persistence.")

    a_tab1, a_tab2, a_tab3 = st.tabs(["📦 Orders", "🍔 Menu Manager", "📊 Analytics"])

    with a_tab1:
        orders = fetch_orders()
        if not orders:
            st.info("No orders in database.")
        else:
            order_df = pd.DataFrame(orders)
            st.dataframe(order_df[["order_id", "customer", "phone", "total", "status", "created_at"]], use_container_width=True)

            selected_order = st.selectbox("Choose order to update", [o["order_id"] for o in orders], key="admin_order")
            new_status = st.selectbox("Set status", ["Confirmed", "Preparing", "Out for Delivery", "Delivered"])
            if st.button("Update Order Status"):
                update_order_status(selected_order, new_status)
                st.success("Order status updated.")
                st.rerun()

    with a_tab2:
        st.subheader("Add Menu Item")
        with st.form("admin_add_menu"):
            m_id = st.text_input("Item ID", placeholder="m100")
            m_name = st.text_input("Name")
            m_cat = st.text_input("Category")
            m_price = st.number_input("Price", min_value=0.0, step=0.5)
            m_desc = st.text_area("Description")
            m_rating = st.slider("Rating", 1.0, 5.0, 4.5, 0.1)
            m_eta = st.text_input("ETA", value="20-30 min")
            is_active = st.checkbox("Active", value=True)
            add_item = st.form_submit_button("Add Item")

        if add_item:
            if not m_id or not m_name or not m_cat:
                st.error("ID, name, and category are required.")
            else:
                conn = get_conn()
                cur = conn.cursor()
                try:
                    cur.execute(
                        """
                        INSERT INTO menu_items (id, name, category, price, description, rating, eta, is_active)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (m_id, m_name, m_cat, m_price, m_desc, m_rating, m_eta, int(is_active)),
                    )
                    conn.commit()
                    st.success("Menu item added.")
                except sqlite3.IntegrityError:
                    st.error("Item ID already exists.")
                finally:
                    conn.close()

        st.subheader("Current Menu")
        st.dataframe(pd.DataFrame(fetch_menu(active_only=False)), use_container_width=True)

    with a_tab3:
        orders = fetch_orders()
        menu = fetch_menu(active_only=False)
        total_revenue = sum(o["total"] for o in orders)
        st.metric("Total Orders", len(orders))
        st.metric("Total Revenue", f"${total_revenue:.2f}")
        st.metric("Menu Items", len(menu))


init_db()
init_state()

st.title("🍽️ FoodFast Pro — Full Food Ordering Website")
st.caption("Includes customer ordering, admin controls, database storage, and location sharing.")

portal = st.sidebar.selectbox("Open portal", ["Customer", "Admin"])
st.sidebar.write("Admin page has full access to orders/menu management.")

if portal == "Customer":
    render_customer_page()
else:
    render_admin_page()
