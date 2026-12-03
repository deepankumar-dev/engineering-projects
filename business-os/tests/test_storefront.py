from core.db import connect
from storefront.generator import generate_storefront


def make_conn():
    c = connect(":memory:")
    c.execute("INSERT INTO products (name, price, stock_qty) VALUES ('Mouse', 799, 10)")
    c.execute("INSERT INTO products (name, price, stock_qty) VALUES ('Sold Out Item', 199, 0)")
    c.commit()
    return c


def test_storefront_lists_product_names_and_prices():
    html_page = generate_storefront(make_conn(), "Test Shop")
    assert "Test Shop" in html_page
    assert "Mouse" in html_page
    assert "799.00" in html_page


def test_out_of_stock_product_has_no_buy_button():
    html_page = generate_storefront(make_conn(), "Test Shop")
    assert "Out of stock" in html_page


def test_in_stock_product_has_payment_link():
    html_page = generate_storefront(make_conn(), "Test Shop", payment_link_template="https://pay.example.com/{product_id}")
    assert "https://pay.example.com/1" in html_page


def test_html_escapes_shop_name():
    html_page = generate_storefront(make_conn(), "Bob's <Shop>")
    assert "<Shop>" not in html_page
    assert "&lt;Shop&gt;" in html_page
