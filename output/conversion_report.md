# Conversion report

16 targets: 5 converted, 11 converted with warnings, 0 unsupported.

A warning means the model computes what PowerCenter would compute, but that looks unintended. Nothing has been corrected.

| Mapping | Target | Outcome | Own warnings | Through upstream models |
|---|---|---|---|---|
| m_FL_JS_STAGING_FULL | stg_customers | converted |  |  |
| m_FL_JS_STAGING_FULL | stg_locations | converted |  |  |
| m_FL_JS_STAGING_FULL | stg_orders | converted with warnings | W1 |  |
| m_FL_JS_STAGING_FULL | stg_order_items | converted |  |  |
| m_FL_JS_STAGING_FULL | stg_products | converted with warnings | W2 |  |
| m_FL_JS_STAGING_FULL | stg_supplies | converted |  |  |
| m_FL_JS_MARTS_ENRICHED | customer_360 | converted with warnings | W3, W4, W5, W6, W7, W8, W9 | W1, W2 |
| m_FL_JS_MARTS_ENRICHED | order_financials | converted with warnings | W4, W5, W6, W7, W8 | W1, W2 |
| m_FL_JS_MARTS_ENRICHED | order_item_enriched | converted with warnings | W4, W5, W6 | W1, W2 |
| m_FL_JS_MARTS_ENRICHED | product_daily_performance | converted with warnings | W4, W5, W6, W10 | W1, W2 |
| m_FL_JS_MARTS_ENRICHED | store_daily_kpis | converted with warnings | W4, W5, W6, W7, W8, W11 | W1, W2 |
| m_FL_JS_MARTS_CORE | customers | converted with warnings | W12 | W1 |
| m_FL_JS_MARTS_CORE | orders | converted with warnings | W13, W14, W15 | W1, W2 |
| m_FL_JS_MARTS_CORE | order_items | converted with warnings | W16 | W1, W2 |
| m_FL_JS_MARTS_CORE | products | converted with warnings |  | W2 |
| m_FL_JS_MARTS_CORE | supplies | converted |  |  |

## Warnings

### W1. Crossed connectors: STG_ORDERS

Mapping `m_FL_JS_STAGING_FULL`. Affects: stg_orders, customer_360, order_financials, order_item_enriched, product_daily_performance, store_daily_kpis, customers, orders, order_items.

**What happens.** Columns are connected to a different column than the one with their name: SUBTOTAL -> SUBTOTAL_CENTS, TAX_PAID -> TAX_PAID_CENTS, ORDER_TOTAL -> ORDER_TOTAL_CENTS, SUBTOTAL_CENTS -> SUBTOTAL, TAX_PAID_CENTS -> TAX_PAID, ORDER_TOTAL_CENTS -> ORDER_TOTAL. So in STG_ORDERS these columns hold each other's values.

**Mitigation.** If unintended, connect each column to its namesake. Check the steps that read them first: some may already compensate for the swap. In dbt, select each of these under its own name:

```sql
subtotal,
tax_paid,
order_total,
subtotal_cents,
tax_paid_cents,
order_total_cents
```

### W2. Crossed connectors: STG_PRODUCTS

Mapping `m_FL_JS_STAGING_FULL`. Affects: stg_products, customer_360, order_financials, order_item_enriched, product_daily_performance, store_daily_kpis, orders, order_items, products.

**What happens.** Columns are connected to a different column than the one with their name: PRODUCT_PRICE -> PRODUCT_PRICE_CENTS, PRODUCT_PRICE_CENTS -> PRODUCT_PRICE. So in STG_PRODUCTS these columns hold each other's values.

**Mitigation.** If unintended, connect each column to its namesake. Check the steps that read them first: some may already compensate for the swap. In dbt, select each of these under its own name:

```sql
product_price,
product_price_cents
```

### W3. Crossed connectors: CUSTOMER_360

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360.

**What happens.** Columns are connected to a different column than the one with their name: LIFETIME_SPEND -> LIFETIME_SPEND_PRETAX, LIFETIME_SPEND_PRETAX -> LIFETIME_TAX_PAID, LIFETIME_TAX_PAID -> LIFETIME_SPEND. So in CUSTOMER_360 these columns hold each other's values.

**Mitigation.** If unintended, connect each column to its namesake. Check the steps that read them first: some may already compensate for the swap. In dbt, select each of these under its own name:

```sql
lifetime_spend,
lifetime_spend_pretax,
lifetime_tax_paid
```

### W4. Join direction: JNR_ADD_CUSTOMERS

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360, order_financials, order_item_enriched, product_daily_performance, store_daily_kpis.

**What happens.** This Master Outer Join keeps every row from SQ_STG_CUSTOMERS (detail) and drops the rows from JNR_ADD_PRODUCTS (master) that have no match. But later logic (EXP_ITEM_CALCULATIONS) handles NULLs in CUSTOMER_NAME. These come from SQ_STG_CUSTOMERS, so its author seems to have expected SQ_STG_CUSTOMERS to be the side that can be missing. If so, unmatched rows from JNR_ADD_PRODUCTS are being lost.

**Mitigation.** If every row from JNR_ADD_PRODUCTS should be kept, change `left join` to `right join` in CTE jnr_add_customers (in PowerCenter: swap which input is master).

```sql
from sq_stg_customers as detail
right join jnr_add_products as master
```

### W5. Join direction: JNR_ADD_LOCATIONS

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360, order_financials, order_item_enriched, product_daily_performance, store_daily_kpis.

**What happens.** This Master Outer Join keeps every row from SQ_STG_LOCATIONS (detail) and drops the rows from JNR_ADD_CUSTOMERS (master) that have no match. But later logic (EXP_ITEM_CALCULATIONS) handles NULLs in LOCATION_NAME, TAX_RATE, REGION. These come from SQ_STG_LOCATIONS, so its author seems to have expected SQ_STG_LOCATIONS to be the side that can be missing. If so, unmatched rows from JNR_ADD_CUSTOMERS are being lost.

**Mitigation.** If every row from JNR_ADD_CUSTOMERS should be kept, change `left join` to `right join` in CTE jnr_add_locations (in PowerCenter: swap which input is master).

```sql
from sq_stg_locations as detail
right join jnr_add_customers as master
```

### W6. Join direction: JNR_ADD_SUPPLIES

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360, order_financials, order_item_enriched, product_daily_performance, store_daily_kpis.

**What happens.** This Master Outer Join keeps every row from AGG_SUPPLIES_BY_PRODUCT (detail) and drops the rows from JNR_ADD_LOCATIONS (master) that have no match. But later logic (EXP_ITEM_CALCULATIONS) handles NULLs in SUPPLY_COST_PER_PRODUCT, HAS_PERISHABLE_SUPPLY. These come from AGG_SUPPLIES_BY_PRODUCT, so its author seems to have expected AGG_SUPPLIES_BY_PRODUCT to be the side that can be missing. If so, unmatched rows from JNR_ADD_LOCATIONS are being lost.

**Mitigation.** If every row from JNR_ADD_LOCATIONS should be kept, change `left join` to `right join` in CTE jnr_add_supplies (in PowerCenter: swap which input is master).

```sql
from agg_supplies_by_product as detail
right join jnr_add_locations as master
```

### W7. Join direction: JNR_ORDERS_ITEMS_AGG

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360, order_financials, store_daily_kpis.

**What happens.** This Master Outer Join keeps every row from AGG_ITEMS_BY_ORDER (detail) and drops the rows from SQ_STG_ORDERS1 (master) that have no match. But later logic (EXP_ORDER_FINANCIALS) handles NULLs in ITEM_LINES, ITEM_REVENUE, ORDER_COGS, ORDER_GROSS_PROFIT, FOOD_ITEM_LINES, DRINK_ITEM_LINES. These come from AGG_ITEMS_BY_ORDER, so its author seems to have expected AGG_ITEMS_BY_ORDER to be the side that can be missing. If so, unmatched rows from SQ_STG_ORDERS1 are being lost.

**Mitigation.** If every row from SQ_STG_ORDERS1 should be kept, change `left join` to `right join` in CTE jnr_orders_items_agg (in PowerCenter: swap which input is master).

```sql
from agg_items_by_order as detail
right join sq_stg_orders1 as master
```

### W8. Variable port order: EXP_CUSTOMER_ORDER_NUM

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360, order_financials, store_daily_kpis.

**What happens.** v_ORDER_SEQUENCE tests v_PREV_CUSTOMER_ID = CUSTOMER_ID, which looks like a comparison with the previous row. But the port list sets v_PREV_CUSTOMER_ID above v_ORDER_SEQUENCE, so this row's value is already stored when v_ORDER_SEQUENCE reads it. The test is really CUSTOMER_ID = CUSTOMER_ID: it gives the same answer on every row (unless a value is NULL), so a change from one row to the next is never noticed.

**Mitigation.** In PowerCenter, move v_PREV_CUSTOMER_ID below v_ORDER_SEQUENCE in the port list. In dbt, calculate it like this instead:

```sql
row_number() over (partition by customer_id order by ordered_at_day, order_id)
```

### W9. Join direction: JNR_CUSTOMERS

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: customer_360.

**What happens.** This Master Outer Join keeps every row from AGGTRANS (detail) and drops the rows from SQ_STG_CUSTOMERS1 (master) that have no match. But later logic (EXP_CUSTOMER_METRICS, EXP_RECENCY1, EXP_RECENCY2) handles NULLs in COUNT_LIFETIME_ORDERS, LAST_ORDERED_AT, LIFETIME_SPEND, LIFETIME_SPEND_PRETAX, LIFETIME_TAX_PAID, LIFETIME_COGS, LIFETIME_GROSS_PROFIT, HIGH_VALUE_ORDERS. These come from AGGTRANS, so its author seems to have expected AGGTRANS to be the side that can be missing. If so, unmatched rows from SQ_STG_CUSTOMERS1 are being lost.

**Mitigation.** If every row from SQ_STG_CUSTOMERS1 should be kept, change `left join` to `right join` in CTE jnr_customers (in PowerCenter: swap which input is master). Also take the join key from the master side, or it will be NULL on the rows you get back: the first line below replaces that column in the select list.

```sql
master.customer_id as customer_id
from aggtrans as detail
right join sq_stg_customers1 as master
```

### W10. Crossed connectors: PRODUCT_DAILY_PERFORMANCE

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: product_daily_performance.

**What happens.** Columns are connected to a different column than the one with their name: PERISHABLE_SALES_FLAG -> MARGIN_PCT, MARGIN_PCT -> PERISHABLE_SALES_FLAG. So in PRODUCT_DAILY_PERFORMANCE these columns hold each other's values.

**Mitigation.** If unintended, connect each column to its namesake. Check the steps that read them first: some may already compensate for the swap. In dbt, select each of these under its own name:

```sql
perishable_sales_flag,
margin_pct
```

### W11. Variable port order: EXP_MARK_FIRST_CUSTOMER

Mapping `m_FL_JS_MARTS_ENRICHED`. Affects: store_daily_kpis.

**What happens.** v_IS_FIRST_CUSTOMER tests v_PREV_LOCATION = LOCATION_ID, v_PREV_DAY = ORDERED_AT_DAY, v_PREV_CUSTOMER = CUSTOMER_ID, which looks like a comparison with the previous row. But the port list sets v_PREV_LOCATION, v_PREV_DAY, v_PREV_CUSTOMER above v_IS_FIRST_CUSTOMER, so this row's value is already stored when v_IS_FIRST_CUSTOMER reads it. The test is really LOCATION_ID = LOCATION_ID, ORDERED_AT_DAY = ORDERED_AT_DAY, CUSTOMER_ID = CUSTOMER_ID: it gives the same answer on every row (unless a value is NULL), so a change from one row to the next is never noticed.

**Mitigation.** In PowerCenter, move v_PREV_LOCATION, v_PREV_DAY, v_PREV_CUSTOMER below v_IS_FIRST_CUSTOMER in the port list. In dbt, calculate it like this instead:

```sql
case when row_number() over (partition by location_id, ordered_at_day, customer_id order by order_id) = 1 then 1 else 0 end
```

### W12. Join direction: JNR_CUSTOMERS_ORDERS

Mapping `m_FL_JS_MARTS_CORE`. Affects: customers.

**What happens.** This Master Outer Join keeps every row from AGG_ORDERS_BY_CUSTOMER (detail) and drops the rows from SQ_STG_CUSTOMERS (master) that have no match. But later logic (EXP_CUSTOMER_METRICS) handles NULLs in LIFETIME_ORDERS, LIFETIME_SPEND, LIFETIME_SPEND_PRETAX, LIFETIME_TAX_PAID. These come from AGG_ORDERS_BY_CUSTOMER, so its author seems to have expected AGG_ORDERS_BY_CUSTOMER to be the side that can be missing. If so, unmatched rows from SQ_STG_CUSTOMERS are being lost.

**Mitigation.** If every row from SQ_STG_CUSTOMERS should be kept, change `left join` to `right join` in CTE jnr_customers_orders (in PowerCenter: swap which input is master).

```sql
from agg_orders_by_customer as detail
right join sq_stg_customers as master
```

### W13. Join direction: JNR_ITEMS_SUPPLIES

Mapping `m_FL_JS_MARTS_CORE`. Affects: orders.

**What happens.** This Master Outer Join keeps every row from AGG_SUPPLIES_BY_PRODUCT2 (detail) and drops the rows from JNR_ITEMS_PRODUCTS (master) that have no match. But later logic (AGG_ITEMS_BY_ORDER) handles NULLs in SUPPLY_COST_PER_PRODUCT. These come from AGG_SUPPLIES_BY_PRODUCT2, so its author seems to have expected AGG_SUPPLIES_BY_PRODUCT2 to be the side that can be missing. If so, unmatched rows from JNR_ITEMS_PRODUCTS are being lost.

**Mitigation.** If every row from JNR_ITEMS_PRODUCTS should be kept, change `left join` to `right join` in CTE jnr_items_supplies (in PowerCenter: swap which input is master).

```sql
from agg_supplies_by_product2 as detail
right join jnr_items_products as master
```

### W14. Join direction: JNR_ORDERS_ITEMS_AGG

Mapping `m_FL_JS_MARTS_CORE`. Affects: orders.

**What happens.** This Master Outer Join keeps every row from AGG_ITEMS_BY_ORDER (detail) and drops the rows from SQ_STG_ORDERS1 (master) that have no match. But later logic (EXP_ORDERS_CALC) handles NULLs in ORDER_ITEMS_SUBTOTAL, ORDER_COST, HAS_FOOD_ITEMS, HAS_DRINK_ITEMS. These come from AGG_ITEMS_BY_ORDER, so its author seems to have expected AGG_ITEMS_BY_ORDER to be the side that can be missing. If so, unmatched rows from SQ_STG_ORDERS1 are being lost.

**Mitigation.** If every row from SQ_STG_ORDERS1 should be kept, change `left join` to `right join` in CTE jnr_orders_items_agg (in PowerCenter: swap which input is master). Also take the join key from the master side, or it will be NULL on the rows you get back: the first line below replaces that column in the select list.

```sql
master.order_id as order_id
from agg_items_by_order as detail
right join sq_stg_orders1 as master
```

### W15. Variable port order: EXP_CUSTOMER_ORDER_NUM

Mapping `m_FL_JS_MARTS_CORE`. Affects: orders.

**What happens.** v_ORDER_SEQUENCE tests v_PREV_CUSTOMER_ID = CUSTOMER_ID, which looks like a comparison with the previous row. But the port list sets v_PREV_CUSTOMER_ID above v_ORDER_SEQUENCE, so this row's value is already stored when v_ORDER_SEQUENCE reads it. The test is really CUSTOMER_ID = CUSTOMER_ID: it gives the same answer on every row (unless a value is NULL), so a change from one row to the next is never noticed.

**Mitigation.** In PowerCenter, move v_PREV_CUSTOMER_ID below v_ORDER_SEQUENCE in the port list. In dbt, calculate it like this instead:

```sql
row_number() over (partition by customer_id order by ordered_at_day, order_id)
```

### W16. Join direction: JNR_ADD_SUPPLY_COST

Mapping `m_FL_JS_MARTS_CORE`. Affects: order_items.

**What happens.** This Master Outer Join keeps every row from AGG_SUPPLIES_BY_PRODUCT (detail) and drops the rows from JNR_ADD_PRODUCTS (master) that have no match. But later logic (EXP_ORDER_ITEMS_CALC) handles NULLs in SUPPLY_COST_PER_PRODUCT, HAS_PERISHABLE_SUPPLY. These come from AGG_SUPPLIES_BY_PRODUCT, so its author seems to have expected AGG_SUPPLIES_BY_PRODUCT to be the side that can be missing. If so, unmatched rows from JNR_ADD_PRODUCTS are being lost.

**Mitigation.** If every row from JNR_ADD_PRODUCTS should be kept, change `left join` to `right join` in CTE jnr_add_supply_cost (in PowerCenter: swap which input is master). Also take the join key from the master side, or it will be NULL on the rows you get back: the first line below replaces that column in the select list.

```sql
master.product_id as product_id
from agg_supplies_by_product as detail
right join jnr_add_products as master
```
