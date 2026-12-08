with orders as (
    select
        customer_id,
        count(*) as number_of_orders,
        min(order_date) as first_order_date,
        max(order_date) as most_recent_order_date
    from {{ ref('stg_orders') }}
    group by customer_id
)

select
    c.customer_id,
    c.first_name,
    c.last_name,
    o.first_order_date,
    o.most_recent_order_date,
    coalesce(o.number_of_orders, 0) as number_of_orders
from {{ ref('stg_customers') }} as c
left join orders as o on o.customer_id = c.customer_id
