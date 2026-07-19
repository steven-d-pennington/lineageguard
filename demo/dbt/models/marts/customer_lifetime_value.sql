select
  customer_id,
  sum(order_total) as lifetime_value,
  count(*) as order_count
from {{ ref('stg_orders') }}
group by 1
