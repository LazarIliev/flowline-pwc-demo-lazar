"""Compare the converted staging and core models with the public dbt Jaffle Shop project.

Reference: https://github.com/dbt-labs/jaffle-shop, models/staging and models/marts,
at commit 5beb145. The views below restate its logic against the same raw data.

The reference is not the specification: we convert what the XML does (ADR 0001).
So each place the XML differs is asserted exactly, with its cause. Everything
else must match row for row.
"""

import pytest

# The reference's models, shortened to the columns compared here. Its money macro,
# cents_to_dollars(x), is (x / 100)::numeric(16, 2).
REFERENCE_VIEWS = """
create temp view ref_stg_orders as
select id as order_id, customer as customer_id, store_id as location_id,
       date_trunc('day', ordered_at) as ordered_at,
       (subtotal / 100)::numeric(16, 2) as subtotal,
       (tax_paid / 100)::numeric(16, 2) as tax_paid,
       (order_total / 100)::numeric(16, 2) as order_total
from raw.raw_orders;

create temp view ref_stg_products as
select sku as product_id, name as product_name, type as product_type,
       description as product_description,
       (price / 100)::numeric(16, 2) as product_price,
       coalesce(type = 'jaffle', false) as is_food_item,
       coalesce(type = 'beverage', false) as is_drink_item
from raw.raw_products;

create temp view ref_stg_supplies as
select id as supply_id, sku as product_id, name as supply_name,
       (cost / 100)::numeric(16, 2) as supply_cost,
       perishable::boolean as is_perishable_supply
from raw.raw_supplies;

create temp view ref_order_items as
with supply_costs as (
    select product_id, sum(supply_cost) as supply_cost
    from ref_stg_supplies group by product_id
)
select i.id as order_item_id, i.order_id, i.sku as product_id, o.ordered_at,
       p.product_name, p.product_price, p.is_food_item, p.is_drink_item, s.supply_cost
from raw.raw_items as i
left join ref_stg_orders as o on i.order_id = o.order_id
left join ref_stg_products as p on i.sku = p.product_id
left join supply_costs as s on i.sku = s.product_id;

create temp view ref_orders as
with items as (
    select order_id,
           sum(supply_cost) as order_cost,
           sum(product_price) as order_items_subtotal,
           count(order_item_id) as count_order_items,
           count(*) filter (is_food_item) as count_food_items,
           count(*) filter (is_drink_item) as count_drink_items
    from ref_order_items group by order_id
)
select o.*, items.* exclude (order_id),
       row_number() over (partition by customer_id order by ordered_at) as customer_order_number
from ref_stg_orders as o
left join items on o.order_id = items.order_id;

create temp view ref_customers as
with totals as (
    select customer_id,
           count(distinct order_id) as count_lifetime_orders,
           min(ordered_at) as first_ordered_at,
           max(ordered_at) as last_ordered_at,
           sum(subtotal) as lifetime_spend_pretax,
           sum(tax_paid) as lifetime_tax_paid,
           sum(order_total) as lifetime_spend
    from ref_orders group by customer_id
)
select c.id as customer_id, c.name as customer_name, totals.* exclude (customer_id),
       case when count_lifetime_orders > 1 then 'returning' else 'new' end as customer_type
from raw.raw_customers as c
left join totals on c.id = totals.customer_id;
"""


@pytest.fixture
def ref(db):
    """The built database, with the reference views added for this connection only."""
    db.execute(REFERENCE_VIEWS)
    return db


def value(db, sql):
    return db.execute(sql).fetchone()[0]


def assert_same_rows(db, ours, reference):
    """Both queries return exactly the same rows, in any order, and at least one."""
    assert value(db, f"select count(*) from ({ours})") > 0
    for first, second in [(ours, reference), (reference, ours)]:
        extra = db.execute(f"({first}) except all ({second})").fetchmany(3)
        assert extra == [], f"rows only on one side, for example {extra}"


def test_customers_items_and_locations_staging_match(ref):
    """Three staging models match exactly. Ours adds `region` to locations."""
    assert_same_rows(
        ref,
        "select customer_id, customer_name from stg_customers",
        "select id, name from raw.raw_customers",
    )
    assert_same_rows(
        ref,
        "select order_item_id, order_id, product_id from stg_order_items",
        "select id, order_id, sku from raw.raw_items",
    )
    assert_same_rows(
        ref,
        "select location_id, location_name, tax_rate, opened_date from stg_locations",
        "select id, name, tax_rate, date_trunc('day', opened_at) from raw.raw_stores",
    )


def test_stg_orders_matches_once_the_crossed_columns_are_swapped_back(ref):
    """DIFFERENCE, crossed connectors: our subtotal_cents is their subtotal, and vice versa."""
    assert_same_rows(
        ref,
        """select order_id, customer_id, location_id, ordered_at_day,
                  subtotal_cents, tax_paid_cents, order_total_cents,  -- these hold dollars
                  subtotal, tax_paid, order_total                     -- these hold cents
           from stg_orders""",
        """select order_id, customer_id, location_id, ordered_at,
                  subtotal, tax_paid, order_total,
                  subtotal * 100, tax_paid * 100, order_total * 100
           from ref_stg_orders""",
    )


def test_stg_products_matches_once_the_crossed_columns_are_swapped_back(ref):
    """DIFFERENCE, crossed connectors on the price. Flags are 1/0 instead of true/false."""
    assert_same_rows(
        ref,
        """select product_id, product_name, product_type, product_description,
                  product_price_cents,  -- holds dollars
                  product_price,        -- holds cents
                  is_food_item, is_drink_item
           from stg_products""",
        """select product_id, product_name, product_type, product_description,
                  product_price, product_price * 100,
                  is_food_item::int, is_drink_item::int
           from ref_stg_products""",
    )


def test_stg_supplies_matches_except_the_perishable_flag(ref):
    """DIFFERENCE: 30 supplies are perishable in the reference and none in ours."""
    assert_same_rows(
        ref,
        "select supply_id, product_id, supply_name, supply_cost from stg_supplies",
        "select supply_id, product_id, supply_name, supply_cost from ref_stg_supplies",
    )
    # The XML tests for 'Y' or '1', and the data holds 'True' or 'False'.
    assert value(ref, "select count(*) from ref_stg_supplies where is_perishable_supply") == 30
    assert value(ref, "select count(*) from stg_supplies where is_perishable = 1") == 0


def test_products_and_supplies_marts_are_copies_of_staging(ref):
    """As in the reference, so the two tests above cover these marts too."""
    for mart in ["products", "supplies"]:
        assert_same_rows(ref, f"select * from {mart}", f"select * from stg_{mart}")


def test_order_items_match_with_price_in_cents(ref):
    """Same rows, flags and supply cost. DIFFERENCE: the price is 100 times theirs."""
    assert_same_rows(
        ref,
        """select order_item_id, order_id, product_id, ordered_at_day, product_name,
                  product_price, is_food_item, is_drink_item,
                  round(supply_cost_per_product, 2)
           from order_items""",
        # Price in cents comes from the crossed connectors into STG_PRODUCTS.
        # Supply cost is not crossed, so it stays in dollars.
        """select order_item_id, order_id, product_id, ordered_at, product_name,
                  product_price * 100, is_food_item::int, is_drink_item::int, supply_cost
           from ref_order_items""",
    )


def test_item_counts_per_order_match(ref):
    """Total, food and drink items per order are the same."""
    assert_same_rows(
        ref,
        """select order_id, count(*), sum(is_food_item), sum(is_drink_item)
           from order_items group by order_id""",
        """select order_id, count_order_items, count_food_items, count_drink_items
           from ref_orders where count_order_items is not null""",
    )


def test_orders_without_items_are_the_only_missing_orders(ref):
    """DIFFERENCE, join direction: the reference keeps 483 orders that we drop."""
    assert value(ref, "select count(*) from ref_orders") == 61948
    assert value(ref, "select count(*) from orders") == 61465
    missing = "from ref_orders where order_id not in (select order_id from orders)"
    assert value(ref, f"select count(*) {missing}") == 483
    assert value(ref, f"select count(*) {missing} and count_order_items is null") == 483
    # They are all worth nothing, so revenue totals are not affected.
    assert value(ref, f"select sum(order_total) {missing}") == 0


def test_the_other_orders_match_apart_from_the_money_scale(ref):
    """Same ids, dates, costs and flags. DIFFERENCE: two money scales are off by 100."""
    assert_same_rows(
        ref,
        """select order_id, customer_id, location_id, ordered_at_day,
                  round(subtotal, 4), round(tax_paid, 4), round(order_total, 4),
                  order_items_subtotal, round(order_cost, 2),
                  has_food_items, has_drink_items
           from orders""",
        # Order amounts are 100 times too SMALL: the mapping computes
        # SUBTOTAL_CENTS / 100, but that column already holds dollars.
        # The items subtotal is 100 times too BIG: it adds up prices in cents.
        """select order_id, customer_id, location_id, ordered_at,
                  round(subtotal / 100, 4), round(tax_paid / 100, 4),
                  round(order_total / 100, 4),
                  order_items_subtotal * 100, order_cost,
                  (count_food_items > 0)::int, (count_drink_items > 0)::int
           from ref_orders
           where count_order_items is not null""",
    )


def test_customer_order_number_differs_because_the_counter_never_restarts(ref):
    """DIFFERENCE, variable port order: they number each customer's orders from 1."""
    starts = "select count(*) from {} where customer_order_number = 1"
    assert value(ref, starts.format("ref_orders")) == 935  # once per customer
    assert value(ref, starts.format("orders")) == 1  # once in the whole table
    assert value(ref, "select max(customer_order_number) from ref_orders") == 231
    assert value(ref, "select max(customer_order_number) from orders") == 61465


def test_customers_match_with_spend_in_cents(ref):
    """Same customers, order counts, dates and type. DIFFERENCE: spend is 100 times theirs."""
    assert_same_rows(
        ref,
        """select customer_id, customer_name, lifetime_orders, first_order_date,
                  last_order_date, customer_type,
                  lifetime_spend, lifetime_spend_pretax, lifetime_tax_paid
           from customers""",
        # Cents because of the crossed connectors into STG_ORDERS.
        """select customer_id, customer_name, count_lifetime_orders, first_ordered_at,
                  last_ordered_at, customer_type,
                  lifetime_spend * 100, lifetime_spend_pretax * 100, lifetime_tax_paid * 100
           from ref_customers""",
    )
