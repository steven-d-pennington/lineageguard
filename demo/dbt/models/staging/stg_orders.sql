select order_id, customer_id, order_total, status, created_at
from {{ source('commerce', 'orders') }}
