"""The sample XML, converted, built by dbt and run on the sample data.

Many expected values look wrong. They are what the mapping really computes: the
converter reproduces its bugs and warns about them (ADR 0001). See "What to
expect when verifying" in docs/implementation-plan.md.
"""

import json

from conftest import ROOT, SAMPLE_XML
from pc2dbt.cli import main

ROW_COUNTS = {
    # staging
    "stg_customers": 935,
    "stg_locations": 6,
    "stg_order_items": 90900,
    "stg_orders": 61948,
    "stg_products": 10,
    "stg_supplies": 65,
    # core marts
    "customers": 935,
    "order_items": 90900,
    "orders": 61465,  # 61948 less the 483 without items
    "products": 10,
    "supplies": 65,
    # enriched marts
    "customer_360": 935,
    "order_financials": 61465,
    "order_item_enriched": 90900,
    "product_daily_performance": 3635,
    "store_daily_kpis": 538,
}


def rows(db, sql):
    return db.execute(sql).fetchall()


def generated_files(project):
    """The files the converter writes, by relative path. Ignores what dbt adds."""
    paths = [*project.glob("*.yml"), *project.glob("*.md"), *project.glob("models/**/*.*")]
    # Hidden files are not ours: dbt writes .user.yml, macOS writes .DS_Store.
    return {str(p.relative_to(project)): p.read_text() for p in paths if p.name[0] != "."}


def test_committed_output_matches_a_fresh_conversion(tmp_path):
    """output/ is up to date with the converter. If not: python -m pc2dbt <xml> -o output/"""
    main([str(SAMPLE_XML), "-o", str(tmp_path)])

    fresh = generated_files(tmp_path)
    committed = generated_files(ROOT / "output")
    assert sorted(committed) == sorted(fresh)
    for name in fresh:
        assert committed[name] == fresh[name], f"output/{name} is stale"


def test_all_16_models_build(built_project):
    """dbt builds every model successfully."""
    results = json.loads((built_project / "project/target/run_results.json").read_text())
    statuses = {r["unique_id"].split(".")[-1]: r["status"] for r in results["results"]}

    assert statuses == {name: "success" for name in ROW_COUNTS}


def test_row_counts(db):
    """Every model has the expected number of rows."""
    counts = {name: rows(db, f"select count(*) from {name}")[0][0] for name in ROW_COUNTS}

    assert counts == ROW_COUNTS


def test_order_counter_never_restarts_per_customer(db):
    """Variable ports in the wrong order: the counter runs 1 to 61465 across all customers."""
    for table in ["orders", "order_financials"]:
        sql = f"""select min(customer_order_number), max(customer_order_number),
                         count(distinct customer_order_number) from {table}"""

        assert rows(db, sql) == [(1, 61465, 61465)], table


def test_unique_customers_is_always_zero(db):
    """The same variable-port bug: no row is ever seen as a customer's first."""
    assert rows(db, "select distinct unique_customers from store_daily_kpis") == [(0,)]


def test_orders_without_items_are_dropped(db):
    """Join direction: exactly the 483 orders with no items are missing from both marts."""
    without_items = """select id from raw.raw_orders
                       where id not in (select order_id from raw.raw_items)"""
    assert len(rows(db, without_items)) == 483

    for table in ["orders", "order_financials"]:
        missing = f"select id from raw.raw_orders except select order_id from {table}"

        assert sorted(rows(db, missing)) == sorted(rows(db, without_items)), table


def test_is_perishable_is_always_zero(db):
    """The mapping looks for 'Y' or '1', but the data says 'True' or 'False'."""
    assert rows(db, "select count(*) from raw.raw_supplies where perishable = 'True'") == [(30,)]

    for table, column in [
        ("stg_supplies", "is_perishable"),
        ("supplies", "is_perishable"),
        ("order_items", "has_perishable_supply"),
        ("order_item_enriched", "has_perishable_supply"),
    ]:
        assert rows(db, f"select distinct {column} from {table}") == [(0,)], table


def test_cents_and_dollar_columns_are_crossed_in_staging(db):
    """Crossed connectors: the *_cents columns hold dollars and the others hold cents."""
    wrong_orders = """
        select count(*) from stg_orders s join raw.raw_orders r on s.order_id = r.id
        where s.subtotal != r.subtotal or s.subtotal_cents != r.subtotal / 100
           or s.tax_paid != r.tax_paid or s.tax_paid_cents != r.tax_paid / 100
           or s.order_total != r.order_total or s.order_total_cents != r.order_total / 100
    """
    wrong_products = """
        select count(*) from stg_products s join raw.raw_products r on s.product_id = r.sku
        where s.product_price != r.price or s.product_price_cents != r.price / 100
    """

    assert rows(db, wrong_orders) == [(0,)]
    assert rows(db, wrong_products) == [(0,)]


def test_customer_360_money_columns_hold_each_others_values(db):
    """Crossed connectors: three columns are rotated, compared with the core customers mart."""
    matching = """
        select count(*) from customer_360 as wide join customers as core using (customer_id)
        where wide.lifetime_spend_pretax = core.lifetime_spend
          and wide.lifetime_tax_paid = core.lifetime_spend_pretax
          and wide.lifetime_spend = core.lifetime_tax_paid
    """

    assert rows(db, matching) == [(935,)]


def test_product_daily_performance_margin_and_perishable_flag_are_swapped(db):
    """Crossed connectors: margin_pct holds the flag (always 0), and the flag holds the margin."""
    sql = """select min(margin_pct), max(margin_pct),
                    min(perishable_sales_flag) > 0.99, max(perishable_sales_flag) < 1
             from product_daily_performance"""

    assert rows(db, sql) == [(0, 0, True, True)]


def test_every_order_is_high_value(db):
    """Totals are in cents but the Router splits at 50, and the smallest total is 416."""
    sql = "select distinct order_value_band from order_financials"
    assert rows(db, sql) == [("HIGH",)]
    assert rows(db, "select min(order_total) from order_financials") == [(416,)]
    not_all_high = "select count(*) from store_daily_kpis where high_value_orders != orders_count"
    assert rows(db, not_all_high) == [(0,)]


def test_all_stores_are_in_region_amer(db):
    """Every tax rate in the sample is below 0.09, so the other two regions are empty."""
    assert rows(db, "select region, count(*) from stg_locations group by region") == [("AMER", 6)]
