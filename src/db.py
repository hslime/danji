# -*- coding: utf-8 -*-
import sqlite3


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn):
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY,
            lawd_cd TEXT NOT NULL,
            deal_ym TEXT NOT NULL,
            deal_date TEXT NOT NULL,
            deal_year INTEGER,
            deal_month INTEGER,
            deal_day INTEGER,
            deal_amount INTEGER,
            exclu_use_ar REAL,
            floor INTEGER,
            apt_seq TEXT,
            apt_nm TEXT,
            apt_dong TEXT,
            sgg_cd TEXT,
            umd_cd TEXT,
            umd_nm TEXT,
            jibun TEXT,
            bonbun TEXT,
            bubun TEXT,
            road_nm TEXT,
            road_nm_sgg_cd TEXT,
            road_nm_cd TEXT,
            road_nm_seq TEXT,
            road_nmb_cd TEXT,
            road_nm_bonbun TEXT,
            road_nm_bubun TEXT,
            build_year INTEGER,
            land_cd TEXT,
            land_leasehold_gbn TEXT,
            sler_gbn TEXT,
            buyer_gbn TEXT,
            cdeal_type TEXT,
            cdeal_day TEXT,
            rgst_date TEXT,
            dealing_gbn TEXT,
            estate_agent_sgg_nm TEXT,
            is_canceled INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_transactions
        ON transactions (apt_seq, exclu_use_ar, floor, deal_date, deal_amount)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS regions (
            lawd_cd TEXT PRIMARY KEY,
            region_name TEXT NOT NULL,
            region_type TEXT NOT NULL DEFAULT 'UNKNOWN',
            parent_code TEXT,
            is_active INTEGER DEFAULT 0,
            description TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute("PRAGMA table_info(regions)")
    region_columns = {row[1] for row in cur.fetchall()}
    if "region_name" not in region_columns:
        cur.execute("ALTER TABLE regions ADD COLUMN region_name TEXT")
    if "region_type" not in region_columns:
        cur.execute("ALTER TABLE regions ADD COLUMN region_type TEXT DEFAULT 'UNKNOWN'")
    if "parent_code" not in region_columns:
        cur.execute("ALTER TABLE regions ADD COLUMN parent_code TEXT")
    if "description" not in region_columns:
        cur.execute("ALTER TABLE regions ADD COLUMN description TEXT")
    if "created_at" not in region_columns:
        cur.execute("ALTER TABLE regions ADD COLUMN created_at TEXT DEFAULT CURRENT_TIMESTAMP")
    if "updated_at" not in region_columns:
        cur.execute("ALTER TABLE regions ADD COLUMN updated_at TEXT DEFAULT CURRENT_TIMESTAMP")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ingestion_month_status (
            lawd_cd TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            status TEXT NOT NULL,
            status_reason TEXT,
            expected_total INTEGER,
            fetched_rows INTEGER,
            raw_items_count INTEGER,
            last_run_at TEXT,
            error_msg TEXT,
            PRIMARY KEY (lawd_cd, yyyymm)
        )
        """
    )

    cur.execute("PRAGMA table_info(ingestion_month_status)")
    columns = {row[1] for row in cur.fetchall()}
    if "status_reason" not in columns:
        cur.execute("ALTER TABLE ingestion_month_status ADD COLUMN status_reason TEXT")
    if "raw_items_count" not in columns:
        cur.execute("ALTER TABLE ingestion_month_status ADD COLUMN raw_items_count INTEGER")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS complex_monthly_stats (
            apt_seq TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            area_bucket TEXT NOT NULL,
            tx_count INTEGER,
            avg_price REAL,
            median_price REAL,
            price_per_py REAL,
            min_price REAL,
            max_price REAL,
            PRIMARY KEY (apt_seq, yyyymm, area_bucket)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS stations (
            station_id TEXT PRIMARY KEY,
            station_name TEXT NOT NULL,
            line_name TEXT,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            source TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_stations_name
        ON stations (station_name)
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_stations_line
        ON stations (line_name)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS complex_nearest_station (
            apt_seq TEXT PRIMARY KEY,
            station_id TEXT NOT NULL,
            station_name TEXT NOT NULL,
            line_name TEXT,
            distance_m REAL NOT NULL,
            station_latitude REAL,
            station_longitude REAL,
            computed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_complex_nearest_station_station
        ON complex_nearest_station (station_id)
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_complex_nearest_station_distance
        ON complex_nearest_station (distance_m)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS schools (
            school_id TEXT PRIMARY KEY,
            school_name TEXT NOT NULL,
            school_level TEXT,
            student_count INTEGER,
            class_count INTEGER,
            address TEXT,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            source TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_schools_name
        ON schools (school_name)
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_schools_level
        ON schools (school_level)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS complex_nearest_school (
            apt_seq TEXT PRIMARY KEY,
            school_id TEXT NOT NULL,
            school_name TEXT NOT NULL,
            school_level TEXT,
            student_count INTEGER,
            class_count INTEGER,
            distance_m REAL NOT NULL,
            school_latitude REAL,
            school_longitude REAL,
            computed_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_complex_nearest_school_school
        ON complex_nearest_school (school_id)
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_complex_nearest_school_distance
        ON complex_nearest_school (distance_m)
        """
    )

    init_villa_schema(conn)
    init_house_schema(conn)

    conn.commit()


def init_villa_schema(conn):
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS villa_transactions (
            id INTEGER PRIMARY KEY,
            lawd_cd TEXT NOT NULL,
            deal_ym TEXT NOT NULL,
            deal_date TEXT NOT NULL,
            deal_year INTEGER,
            deal_month INTEGER,
            deal_day INTEGER,
            deal_amount INTEGER,
            exclu_use_ar REAL,
            land_ar REAL,
            floor INTEGER,
            house_type TEXT,
            bldg_id TEXT,
            bldg_nm TEXT,
            sgg_cd TEXT,
            umd_cd TEXT,
            umd_nm TEXT,
            jibun TEXT,
            bonbun TEXT,
            bubun TEXT,
            road_nm TEXT,
            road_nm_sgg_cd TEXT,
            road_nm_cd TEXT,
            road_nm_seq TEXT,
            road_nmb_cd TEXT,
            road_nm_bonbun TEXT,
            road_nm_bubun TEXT,
            build_year INTEGER,
            sler_gbn TEXT,
            buyer_gbn TEXT,
            cdeal_type TEXT,
            cdeal_day TEXT,
            rgst_date TEXT,
            dealing_gbn TEXT,
            estate_agent_sgg_nm TEXT,
            is_canceled INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_villa_transactions
        ON villa_transactions (bldg_id, exclu_use_ar, floor, deal_date, deal_amount)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS villa_buildings (
            bldg_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            house_type TEXT,
            address TEXT,
            jibun TEXT,
            road_address TEXT,
            build_year INTEGER,
            latitude REAL,
            longitude REAL,
            lawd_cd TEXT,
            umd_cd TEXT,
            last_updated TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_villa_buildings_lawd_cd ON villa_buildings (lawd_cd)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_villa_buildings_umd_cd ON villa_buildings (umd_cd)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_villa_buildings_build_year ON villa_buildings (build_year)"
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS villa_monthly_stats (
            bldg_id TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            area_bucket TEXT NOT NULL,
            tx_count INTEGER,
            avg_price REAL,
            median_price REAL,
            price_per_py REAL,
            min_price REAL,
            max_price REAL,
            PRIMARY KEY (bldg_id, yyyymm, area_bucket)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS villa_ingestion_status (
            lawd_cd TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            status TEXT NOT NULL,
            status_reason TEXT,
            expected_total INTEGER,
            fetched_rows INTEGER,
            raw_items_count INTEGER,
            last_run_at TEXT,
            error_msg TEXT,
            PRIMARY KEY (lawd_cd, yyyymm)
        )
        """
    )

    conn.commit()


def init_house_schema(conn):
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS house_transactions (
            id INTEGER PRIMARY KEY,
            lawd_cd TEXT NOT NULL,
            deal_ym TEXT NOT NULL,
            deal_date TEXT NOT NULL,
            deal_year INTEGER,
            deal_month INTEGER,
            deal_day INTEGER,
            deal_amount INTEGER,
            exclu_use_ar REAL,
            land_ar REAL,
            house_type TEXT,
            bldg_id TEXT,
            bldg_nm TEXT,
            sgg_cd TEXT,
            umd_cd TEXT,
            umd_nm TEXT,
            jibun TEXT,
            bonbun TEXT,
            bubun TEXT,
            road_nm TEXT,
            road_nm_sgg_cd TEXT,
            road_nm_cd TEXT,
            road_nm_seq TEXT,
            road_nmb_cd TEXT,
            road_nm_bonbun TEXT,
            road_nm_bubun TEXT,
            build_year INTEGER,
            sler_gbn TEXT,
            buyer_gbn TEXT,
            cdeal_type TEXT,
            cdeal_day TEXT,
            rgst_date TEXT,
            dealing_gbn TEXT,
            estate_agent_sgg_nm TEXT,
            is_canceled INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # house_transactions: floor 없으므로 UNIQUE에서 제외
    cur.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_house_transactions
        ON house_transactions (bldg_id, exclu_use_ar, deal_date, deal_amount)
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS house_buildings (
            bldg_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            house_type TEXT,
            address TEXT,
            jibun TEXT,
            road_address TEXT,
            build_year INTEGER,
            latitude REAL,
            longitude REAL,
            lawd_cd TEXT,
            umd_cd TEXT,
            last_updated TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_house_buildings_lawd_cd ON house_buildings (lawd_cd)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_house_buildings_umd_cd ON house_buildings (umd_cd)"
    )
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_house_buildings_build_year ON house_buildings (build_year)"
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS house_monthly_stats (
            bldg_id TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            area_bucket TEXT NOT NULL,
            tx_count INTEGER,
            avg_price REAL,
            median_price REAL,
            price_per_py REAL,
            min_price REAL,
            max_price REAL,
            PRIMARY KEY (bldg_id, yyyymm, area_bucket)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS house_ingestion_status (
            lawd_cd TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            status TEXT NOT NULL,
            status_reason TEXT,
            expected_total INTEGER,
            fetched_rows INTEGER,
            raw_items_count INTEGER,
            last_run_at TEXT,
            error_msg TEXT,
            PRIMARY KEY (lawd_cd, yyyymm)
        )
        """
    )

    conn.commit()


def upsert_transaction(conn, row):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day, deal_amount,
            exclu_use_ar, floor, apt_seq, apt_nm, apt_dong, sgg_cd, umd_cd, umd_nm,
            jibun, bonbun, bubun, road_nm, road_nm_sgg_cd, road_nm_cd, road_nm_seq,
            road_nmb_cd, road_nm_bonbun, road_nm_bubun, build_year, land_cd,
            land_leasehold_gbn, sler_gbn, buyer_gbn, cdeal_type, cdeal_day, rgst_date,
            dealing_gbn, estate_agent_sgg_nm, is_canceled
        ) VALUES (
            :lawd_cd, :deal_ym, :deal_date, :deal_year, :deal_month, :deal_day, :deal_amount,
            :exclu_use_ar, :floor, :apt_seq, :apt_nm, :apt_dong, :sgg_cd, :umd_cd, :umd_nm,
            :jibun, :bonbun, :bubun, :road_nm, :road_nm_sgg_cd, :road_nm_cd, :road_nm_seq,
            :road_nmb_cd, :road_nm_bonbun, :road_nm_bubun, :build_year, :land_cd,
            :land_leasehold_gbn, :sler_gbn, :buyer_gbn, :cdeal_type, :cdeal_day, :rgst_date,
            :dealing_gbn, :estate_agent_sgg_nm, :is_canceled
        )
        ON CONFLICT(apt_seq, exclu_use_ar, floor, deal_date, deal_amount) DO UPDATE SET
            lawd_cd = excluded.lawd_cd,
            deal_ym = excluded.deal_ym,
            deal_year = excluded.deal_year,
            deal_month = excluded.deal_month,
            deal_day = excluded.deal_day,
            exclu_use_ar = excluded.exclu_use_ar,
            floor = excluded.floor,
            apt_nm = excluded.apt_nm,
            apt_dong = excluded.apt_dong,
            sgg_cd = excluded.sgg_cd,
            umd_cd = excluded.umd_cd,
            umd_nm = excluded.umd_nm,
            jibun = excluded.jibun,
            bonbun = excluded.bonbun,
            bubun = excluded.bubun,
            road_nm = excluded.road_nm,
            road_nm_sgg_cd = excluded.road_nm_sgg_cd,
            road_nm_cd = excluded.road_nm_cd,
            road_nm_seq = excluded.road_nm_seq,
            road_nmb_cd = excluded.road_nmb_cd,
            road_nm_bonbun = excluded.road_nm_bonbun,
            road_nm_bubun = excluded.road_nm_bubun,
            build_year = excluded.build_year,
            land_cd = excluded.land_cd,
            land_leasehold_gbn = excluded.land_leasehold_gbn,
            sler_gbn = excluded.sler_gbn,
            buyer_gbn = excluded.buyer_gbn,
            cdeal_type = excluded.cdeal_type,
            cdeal_day = excluded.cdeal_day,
            rgst_date = excluded.rgst_date,
            dealing_gbn = excluded.dealing_gbn,
            estate_agent_sgg_nm = excluded.estate_agent_sgg_nm,
            is_canceled = excluded.is_canceled,
            updated_at = CURRENT_TIMESTAMP
        """,
        row,
    )


def update_ingestion_status(
    conn,
    lawd_cd,
    yyyymm,
    status,
    expected_total,
    fetched_rows,
    raw_items_count=None,
    error_msg=None,
    status_reason=None,
):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO ingestion_month_status (
            lawd_cd, yyyymm, status, status_reason, expected_total, fetched_rows, raw_items_count, last_run_at, error_msg
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
        ON CONFLICT(lawd_cd, yyyymm) DO UPDATE SET
            status = excluded.status,
            status_reason = excluded.status_reason,
            expected_total = excluded.expected_total,
            fetched_rows = excluded.fetched_rows,
            raw_items_count = excluded.raw_items_count,
            last_run_at = excluded.last_run_at,
            error_msg = excluded.error_msg
        """,
        (
            lawd_cd,
            yyyymm,
            status,
            status_reason,
            expected_total,
            fetched_rows,
            raw_items_count,
            error_msg,
        ),
    )
    conn.commit()


def count_month_rows(conn, lawd_cd, yyyymm):
    cur = conn.cursor()
    cur.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM transactions
        WHERE lawd_cd = ? AND deal_ym = ?
        """,
        (lawd_cd, yyyymm),
    )
    return cur.fetchone()[0]


# ── villa ──────────────────────────────────────────────────────────────────

def upsert_villa_transaction(conn, row):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO villa_transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day, deal_amount,
            exclu_use_ar, land_ar, floor, house_type, bldg_id, bldg_nm,
            sgg_cd, umd_cd, umd_nm, jibun, bonbun, bubun,
            road_nm, road_nm_sgg_cd, road_nm_cd, road_nm_seq,
            road_nmb_cd, road_nm_bonbun, road_nm_bubun,
            build_year, sler_gbn, buyer_gbn, cdeal_type, cdeal_day,
            rgst_date, dealing_gbn, estate_agent_sgg_nm, is_canceled
        ) VALUES (
            :lawd_cd, :deal_ym, :deal_date, :deal_year, :deal_month, :deal_day, :deal_amount,
            :exclu_use_ar, :land_ar, :floor, :house_type, :bldg_id, :bldg_nm,
            :sgg_cd, :umd_cd, :umd_nm, :jibun, :bonbun, :bubun,
            :road_nm, :road_nm_sgg_cd, :road_nm_cd, :road_nm_seq,
            :road_nmb_cd, :road_nm_bonbun, :road_nm_bubun,
            :build_year, :sler_gbn, :buyer_gbn, :cdeal_type, :cdeal_day,
            :rgst_date, :dealing_gbn, :estate_agent_sgg_nm, :is_canceled
        )
        ON CONFLICT(bldg_id, exclu_use_ar, floor, deal_date, deal_amount) DO UPDATE SET
            lawd_cd = excluded.lawd_cd,
            deal_ym = excluded.deal_ym,
            deal_year = excluded.deal_year,
            deal_month = excluded.deal_month,
            deal_day = excluded.deal_day,
            land_ar = excluded.land_ar,
            house_type = excluded.house_type,
            bldg_nm = excluded.bldg_nm,
            sgg_cd = excluded.sgg_cd,
            umd_cd = excluded.umd_cd,
            umd_nm = excluded.umd_nm,
            jibun = excluded.jibun,
            bonbun = excluded.bonbun,
            bubun = excluded.bubun,
            road_nm = excluded.road_nm,
            road_nm_sgg_cd = excluded.road_nm_sgg_cd,
            road_nm_cd = excluded.road_nm_cd,
            road_nm_seq = excluded.road_nm_seq,
            road_nmb_cd = excluded.road_nmb_cd,
            road_nm_bonbun = excluded.road_nm_bonbun,
            road_nm_bubun = excluded.road_nm_bubun,
            build_year = excluded.build_year,
            sler_gbn = excluded.sler_gbn,
            buyer_gbn = excluded.buyer_gbn,
            cdeal_type = excluded.cdeal_type,
            cdeal_day = excluded.cdeal_day,
            rgst_date = excluded.rgst_date,
            dealing_gbn = excluded.dealing_gbn,
            estate_agent_sgg_nm = excluded.estate_agent_sgg_nm,
            is_canceled = excluded.is_canceled,
            updated_at = CURRENT_TIMESTAMP
        """,
        row,
    )


def update_villa_ingestion_status(
    conn, lawd_cd, yyyymm, status, expected_total, fetched_rows,
    raw_items_count=None, error_msg=None, status_reason=None,
):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO villa_ingestion_status (
            lawd_cd, yyyymm, status, status_reason, expected_total,
            fetched_rows, raw_items_count, last_run_at, error_msg
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
        ON CONFLICT(lawd_cd, yyyymm) DO UPDATE SET
            status = excluded.status,
            status_reason = excluded.status_reason,
            expected_total = excluded.expected_total,
            fetched_rows = excluded.fetched_rows,
            raw_items_count = excluded.raw_items_count,
            last_run_at = excluded.last_run_at,
            error_msg = excluded.error_msg
        """,
        (lawd_cd, yyyymm, status, status_reason, expected_total,
         fetched_rows, raw_items_count, error_msg),
    )
    conn.commit()


def count_villa_month_rows(conn, lawd_cd, yyyymm):
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM villa_transactions WHERE lawd_cd = ? AND deal_ym = ?",
        (lawd_cd, yyyymm),
    )
    return cur.fetchone()[0]


# ── house ─────────────────────────────────────────────────────────────────

def upsert_house_transaction(conn, row):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO house_transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day, deal_amount,
            exclu_use_ar, land_ar, house_type, bldg_id, bldg_nm,
            sgg_cd, umd_cd, umd_nm, jibun, bonbun, bubun,
            road_nm, road_nm_sgg_cd, road_nm_cd, road_nm_seq,
            road_nmb_cd, road_nm_bonbun, road_nm_bubun,
            build_year, sler_gbn, buyer_gbn, cdeal_type, cdeal_day,
            rgst_date, dealing_gbn, estate_agent_sgg_nm, is_canceled
        ) VALUES (
            :lawd_cd, :deal_ym, :deal_date, :deal_year, :deal_month, :deal_day, :deal_amount,
            :exclu_use_ar, :land_ar, :house_type, :bldg_id, :bldg_nm,
            :sgg_cd, :umd_cd, :umd_nm, :jibun, :bonbun, :bubun,
            :road_nm, :road_nm_sgg_cd, :road_nm_cd, :road_nm_seq,
            :road_nmb_cd, :road_nm_bonbun, :road_nm_bubun,
            :build_year, :sler_gbn, :buyer_gbn, :cdeal_type, :cdeal_day,
            :rgst_date, :dealing_gbn, :estate_agent_sgg_nm, :is_canceled
        )
        ON CONFLICT(bldg_id, exclu_use_ar, deal_date, deal_amount) DO UPDATE SET
            lawd_cd = excluded.lawd_cd,
            deal_ym = excluded.deal_ym,
            deal_year = excluded.deal_year,
            deal_month = excluded.deal_month,
            deal_day = excluded.deal_day,
            land_ar = excluded.land_ar,
            house_type = excluded.house_type,
            bldg_nm = excluded.bldg_nm,
            sgg_cd = excluded.sgg_cd,
            umd_cd = excluded.umd_cd,
            umd_nm = excluded.umd_nm,
            jibun = excluded.jibun,
            bonbun = excluded.bonbun,
            bubun = excluded.bubun,
            road_nm = excluded.road_nm,
            road_nm_sgg_cd = excluded.road_nm_sgg_cd,
            road_nm_cd = excluded.road_nm_cd,
            road_nm_seq = excluded.road_nm_seq,
            road_nmb_cd = excluded.road_nmb_cd,
            road_nm_bonbun = excluded.road_nm_bonbun,
            road_nm_bubun = excluded.road_nm_bubun,
            build_year = excluded.build_year,
            sler_gbn = excluded.sler_gbn,
            buyer_gbn = excluded.buyer_gbn,
            cdeal_type = excluded.cdeal_type,
            cdeal_day = excluded.cdeal_day,
            rgst_date = excluded.rgst_date,
            dealing_gbn = excluded.dealing_gbn,
            estate_agent_sgg_nm = excluded.estate_agent_sgg_nm,
            is_canceled = excluded.is_canceled,
            updated_at = CURRENT_TIMESTAMP
        """,
        row,
    )


def update_house_ingestion_status(
    conn, lawd_cd, yyyymm, status, expected_total, fetched_rows,
    raw_items_count=None, error_msg=None, status_reason=None,
):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO house_ingestion_status (
            lawd_cd, yyyymm, status, status_reason, expected_total,
            fetched_rows, raw_items_count, last_run_at, error_msg
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
        ON CONFLICT(lawd_cd, yyyymm) DO UPDATE SET
            status = excluded.status,
            status_reason = excluded.status_reason,
            expected_total = excluded.expected_total,
            fetched_rows = excluded.fetched_rows,
            raw_items_count = excluded.raw_items_count,
            last_run_at = excluded.last_run_at,
            error_msg = excluded.error_msg
        """,
        (lawd_cd, yyyymm, status, status_reason, expected_total,
         fetched_rows, raw_items_count, error_msg),
    )
    conn.commit()


def count_house_month_rows(conn, lawd_cd, yyyymm):
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM house_transactions WHERE lawd_cd = ? AND deal_ym = ?",
        (lawd_cd, yyyymm),
    )
    return cur.fetchone()[0]
