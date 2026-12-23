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

CREATE TEMP TABLE synthetic_order (
    link text PRIMARY KEY, customer text NOT NULL, merchant text NOT NULL,
    city text NOT NULL, amount bigint NOT NULL CHECK(amount>0), day date NOT NULL,
    minute smallint NOT NULL CHECK(minute BETWEEN 0 AND 1439),
    UNIQUE(link,day,merchant)
) ON COMMIT DROP;
CREATE TEMP TABLE synthetic_capture (
    event text PRIMARY KEY, merchant text NOT NULL, reference text NOT NULL,
    amount bigint NOT NULL CHECK(amount>0), link text, day date NOT NULL,
    minute smallint NOT NULL CHECK(minute BETWEEN 0 AND 1439),
    FOREIGN KEY(link,day,merchant) REFERENCES synthetic_order(link,day,merchant)
) ON COMMIT DROP;
