select
  created_at::date as order_date,
  sum(order_total) as revenue,
  count(*) as order_count
from {{ ref('stg_orders') }}
group by 1
