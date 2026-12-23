-- Session-local staging for observed rows only. No grants to the API.
CREATE TEMP TABLE olist_payment (
    row_id text PRIMARY KEY, purchase_day date NOT NULL,
    brl_cents bigint NOT NULL CHECK (brl_cents>0), method text NOT NULL,
    order_id text
) ON COMMIT DROP;
CREATE TEMP TABLE rel_f1_result (
    row_id text PRIMARY KEY, race_day date NOT NULL,
    race_id bigint NOT NULL, driver_id bigint NOT NULL, constructor_id bigint
) ON COMMIT DROP;
