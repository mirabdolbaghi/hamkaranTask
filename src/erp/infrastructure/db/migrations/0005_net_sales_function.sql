CREATE OR REPLACE FUNCTION source.net_sales(
    p_start_date date,
    p_end_date date,
    p_service_id int DEFAULT NULL
)
RETURNS bigint
LANGUAGE sql
STABLE
AS $$
    SELECT COALESCE(
        sum(l.qty * l.unit_rial * (100 - l.discount_pct) / 100),
        0
    )::bigint
    FROM source.invoices i
    JOIN source.lines l ON l.invoice_id = i.id
    WHERE i.status = 'posted'
      AND i.issued >= p_start_date
      AND i.issued <= p_end_date
      AND (p_service_id IS NULL OR l.service_id = p_service_id)
$$;
