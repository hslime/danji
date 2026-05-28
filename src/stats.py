# -*- coding: utf-8 -*-
from .db import connect


def month_range(start_yyyymm, end_yyyymm):
    start_y = int(start_yyyymm[:4])
    start_m = int(start_yyyymm[4:])
    end_y = int(end_yyyymm[:4])
    end_m = int(end_yyyymm[4:])

    ym = start_y * 12 + (start_m - 1)
    end = end_y * 12 + (end_m - 1)

    while ym <= end:
        y = ym // 12
        m = ym % 12 + 1
        yield f"{y:04d}{m:02d}"
        ym += 1


def aggregate_month(conn, yyyymm):
    cur = conn.cursor()

    cur.execute(
        """
        WITH base AS (
            SELECT
                apt_seq,
                deal_ym AS yyyymm,
                deal_amount,
                exclu_use_ar,
                CASE
                    WHEN exclu_use_ar < 59 THEN 'LT59'
                    WHEN exclu_use_ar < 84 THEN 'B59'
                    WHEN exclu_use_ar < 102 THEN 'B84'
                    WHEN exclu_use_ar < 135 THEN 'B102'
                    ELSE 'GT'
                END AS area_bucket,
                (deal_amount / (exclu_use_ar / 3.3058)) AS price_per_py
            FROM transactions
            WHERE deal_ym = ?
              AND is_canceled = 0
              AND apt_seq IS NOT NULL
              AND deal_amount IS NOT NULL
              AND exclu_use_ar IS NOT NULL
        ),
        ordered AS (
            SELECT
                apt_seq,
                yyyymm,
                area_bucket,
                deal_amount,
                price_per_py,
                ROW_NUMBER() OVER (
                    PARTITION BY apt_seq, yyyymm, area_bucket
                    ORDER BY deal_amount
                ) AS rn,
                COUNT(*) OVER (
                    PARTITION BY apt_seq, yyyymm, area_bucket
                ) AS cnt
            FROM base
        ),
        median_calc AS (
            SELECT
                apt_seq,
                yyyymm,
                area_bucket,
                AVG(deal_amount) AS median_price
            FROM ordered
            WHERE rn IN ((cnt + 1) / 2, (cnt + 2) / 2)
            GROUP BY apt_seq, yyyymm, area_bucket
        ),
        agg AS (
            SELECT
                apt_seq,
                yyyymm,
                area_bucket,
                COUNT(*) AS tx_count,
                AVG(deal_amount) AS avg_price,
                AVG(price_per_py) AS price_per_py,
                MIN(deal_amount) AS min_price,
                MAX(deal_amount) AS max_price
            FROM base
            GROUP BY apt_seq, yyyymm, area_bucket
        )
        INSERT INTO complex_monthly_stats (
            apt_seq, yyyymm, area_bucket, tx_count,
            avg_price, median_price, price_per_py,
            min_price, max_price
        )
        SELECT
            agg.apt_seq,
            agg.yyyymm,
            agg.area_bucket,
            agg.tx_count,
            agg.avg_price,
            median_calc.median_price,
            agg.price_per_py,
            agg.min_price,
            agg.max_price
        FROM agg
        LEFT JOIN median_calc
          ON agg.apt_seq = median_calc.apt_seq
         AND agg.yyyymm = median_calc.yyyymm
         AND agg.area_bucket = median_calc.area_bucket
        ON CONFLICT(apt_seq, yyyymm, area_bucket) DO UPDATE SET
            tx_count = excluded.tx_count,
            avg_price = excluded.avg_price,
            median_price = excluded.median_price,
            price_per_py = excluded.price_per_py,
            min_price = excluded.min_price,
            max_price = excluded.max_price
        """,
        (yyyymm,),
    )
    conn.commit()


def aggregate_range(db_path, start_yyyymm, end_yyyymm):
    conn = connect(db_path)
    for yyyymm in month_range(start_yyyymm, end_yyyymm):
        aggregate_month(conn, yyyymm)


# ── 연립다세대 (villa) ───────────────────────────────────────────────────────

_VILLA_AGG_SQL = """
WITH base AS (
    SELECT
        bldg_id,
        deal_ym AS yyyymm,
        deal_amount,
        exclu_use_ar,
        CASE
            WHEN exclu_use_ar < 59  THEN 'LT59'
            WHEN exclu_use_ar < 84  THEN 'B59'
            WHEN exclu_use_ar < 102 THEN 'B84'
            WHEN exclu_use_ar < 135 THEN 'B102'
            ELSE 'GT'
        END AS area_bucket,
        (deal_amount / (exclu_use_ar / 3.3058)) AS price_per_py
    FROM villa_transactions
    WHERE deal_ym = ?
      AND is_canceled = 0
      AND bldg_id IS NOT NULL
      AND deal_amount IS NOT NULL
      AND exclu_use_ar IS NOT NULL
),
ordered AS (
    SELECT
        bldg_id, yyyymm, area_bucket, deal_amount, price_per_py,
        ROW_NUMBER() OVER (PARTITION BY bldg_id, yyyymm, area_bucket ORDER BY deal_amount) AS rn,
        COUNT(*) OVER (PARTITION BY bldg_id, yyyymm, area_bucket) AS cnt
    FROM base
),
median_calc AS (
    SELECT bldg_id, yyyymm, area_bucket, AVG(deal_amount) AS median_price
    FROM ordered
    WHERE rn IN ((cnt + 1) / 2, (cnt + 2) / 2)
    GROUP BY bldg_id, yyyymm, area_bucket
),
agg AS (
    SELECT
        bldg_id, yyyymm, area_bucket,
        COUNT(*) AS tx_count,
        AVG(deal_amount) AS avg_price,
        AVG(price_per_py) AS price_per_py,
        MIN(deal_amount) AS min_price,
        MAX(deal_amount) AS max_price
    FROM base
    GROUP BY bldg_id, yyyymm, area_bucket
)
INSERT INTO villa_monthly_stats (
    bldg_id, yyyymm, area_bucket, tx_count,
    avg_price, median_price, price_per_py, min_price, max_price
)
SELECT
    agg.bldg_id, agg.yyyymm, agg.area_bucket, agg.tx_count,
    agg.avg_price, median_calc.median_price,
    agg.price_per_py, agg.min_price, agg.max_price
FROM agg
LEFT JOIN median_calc
  ON agg.bldg_id = median_calc.bldg_id
 AND agg.yyyymm = median_calc.yyyymm
 AND agg.area_bucket = median_calc.area_bucket
ON CONFLICT(bldg_id, yyyymm, area_bucket) DO UPDATE SET
    tx_count = excluded.tx_count,
    avg_price = excluded.avg_price,
    median_price = excluded.median_price,
    price_per_py = excluded.price_per_py,
    min_price = excluded.min_price,
    max_price = excluded.max_price
"""


def aggregate_villa_month(conn, yyyymm):
    conn.cursor().execute(_VILLA_AGG_SQL, (yyyymm,))
    conn.commit()


def aggregate_villa_range(db_path, start_yyyymm, end_yyyymm):
    conn = connect(db_path)
    for yyyymm in month_range(start_yyyymm, end_yyyymm):
        aggregate_villa_month(conn, yyyymm)


# ── 단독다가구 (house) ───────────────────────────────────────────────────────

_HOUSE_AGG_SQL = """
WITH base AS (
    SELECT
        bldg_id,
        deal_ym AS yyyymm,
        deal_amount,
        exclu_use_ar,
        CASE
            WHEN exclu_use_ar < 59  THEN 'LT59'
            WHEN exclu_use_ar < 84  THEN 'B59'
            WHEN exclu_use_ar < 102 THEN 'B84'
            WHEN exclu_use_ar < 135 THEN 'B102'
            ELSE 'GT'
        END AS area_bucket,
        (deal_amount / (exclu_use_ar / 3.3058)) AS price_per_py
    FROM house_transactions
    WHERE deal_ym = ?
      AND is_canceled = 0
      AND bldg_id IS NOT NULL
      AND deal_amount IS NOT NULL
      AND exclu_use_ar IS NOT NULL
),
ordered AS (
    SELECT
        bldg_id, yyyymm, area_bucket, deal_amount, price_per_py,
        ROW_NUMBER() OVER (PARTITION BY bldg_id, yyyymm, area_bucket ORDER BY deal_amount) AS rn,
        COUNT(*) OVER (PARTITION BY bldg_id, yyyymm, area_bucket) AS cnt
    FROM base
),
median_calc AS (
    SELECT bldg_id, yyyymm, area_bucket, AVG(deal_amount) AS median_price
    FROM ordered
    WHERE rn IN ((cnt + 1) / 2, (cnt + 2) / 2)
    GROUP BY bldg_id, yyyymm, area_bucket
),
agg AS (
    SELECT
        bldg_id, yyyymm, area_bucket,
        COUNT(*) AS tx_count,
        AVG(deal_amount) AS avg_price,
        AVG(price_per_py) AS price_per_py,
        MIN(deal_amount) AS min_price,
        MAX(deal_amount) AS max_price
    FROM base
    GROUP BY bldg_id, yyyymm, area_bucket
)
INSERT INTO house_monthly_stats (
    bldg_id, yyyymm, area_bucket, tx_count,
    avg_price, median_price, price_per_py, min_price, max_price
)
SELECT
    agg.bldg_id, agg.yyyymm, agg.area_bucket, agg.tx_count,
    agg.avg_price, median_calc.median_price,
    agg.price_per_py, agg.min_price, agg.max_price
FROM agg
LEFT JOIN median_calc
  ON agg.bldg_id = median_calc.bldg_id
 AND agg.yyyymm = median_calc.yyyymm
 AND agg.area_bucket = median_calc.area_bucket
ON CONFLICT(bldg_id, yyyymm, area_bucket) DO UPDATE SET
    tx_count = excluded.tx_count,
    avg_price = excluded.avg_price,
    median_price = excluded.median_price,
    price_per_py = excluded.price_per_py,
    min_price = excluded.min_price,
    max_price = excluded.max_price
"""


def aggregate_house_month(conn, yyyymm):
    conn.cursor().execute(_HOUSE_AGG_SQL, (yyyymm,))
    conn.commit()


def aggregate_house_range(db_path, start_yyyymm, end_yyyymm):
    conn = connect(db_path)
    for yyyymm in month_range(start_yyyymm, end_yyyymm):
        aggregate_house_month(conn, yyyymm)
