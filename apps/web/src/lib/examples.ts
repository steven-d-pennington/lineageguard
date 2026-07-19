export const examples = {
  rename: {
    label: "Dangerous column rename",
    sql: "ALTER TABLE commerce.orders\nRENAME COLUMN customer_id TO buyer_id;",
  },
  nullable: {
    label: "Safe nullable column",
    sql: "ALTER TABLE commerce.orders\nADD COLUMN delivery_notes text;",
  },
  narrowing: {
    label: "Risky type reduction",
    sql: "ALTER TABLE commerce.orders\nALTER COLUMN order_total TYPE integer;",
  },
} as const;
