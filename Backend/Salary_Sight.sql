-- ECL Salary Database Schema for MySQL (8.0.19+)
--
-- Run as the application user against the existing database, e.g.
--   mysql -u ecl_app -p payroll_data < Salary_Sight.sql
-- The database itself (utf8mb4 / utf8mb4_unicode_ci) is created by an admin.
-- Re-runnable: every statement is IF NOT EXISTS; indexes are declared inside
-- CREATE TABLE because MySQL has no CREATE INDEX IF NOT EXISTS.
-- No separate person_no index: person_no already leads the primary key.
-- Changing a primary key of an existing table is NOT done here: drop the
-- table and re-run this script (then re-ingest) to migrate.

-- Employee Master Table
CREATE TABLE IF NOT EXISTS employee_master (
    person_no              VARCHAR(100) NOT NULL,
    employee_name          TEXT,
    designation            TEXT,

    month_year             DATE NOT NULL,
    for_period             TEXT,

    personnel_area         VARCHAR(100) NOT NULL,
    personnel_subarea      TEXT,

    employee_group         TEXT,
    employee_subgroup      TEXT,

    pay_scale_type         TEXT,
    pay_scale_area         TEXT,
    pay_scale_group        TEXT,
    pay_scale_level        TEXT,

    bank_account_number    TEXT,
    ifsc_code              TEXT,
    pf_number              TEXT,
    aadhar_no              TEXT,
    pan_no                 TEXT,

    profit_center          TEXT,
    cost_center            TEXT,

    basic_pay              DECIMAL(15,2),
    basic_pay_adjustment   DECIMAL(15,2),

    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    -- One row per employee per area; month_year is the month the row was
    -- last taken from (the latest uploaded month wins, see
    -- batch_upsert_employee_master).
    PRIMARY KEY (person_no, personnel_area),
    INDEX idx_personnel_area (personnel_area),
    INDEX idx_month_year (month_year)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Area Master Table
CREATE TABLE IF NOT EXISTS area_master (
    area_id            INT AUTO_INCREMENT PRIMARY KEY,
    personnel_area     VARCHAR(100) NOT NULL,
    personnel_subarea  TEXT,
    created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- Salary Register Template Table
-- Note: Year-specific tables (salaryregister2024, salaryregister2025, etc.)
-- will be created dynamically by the application with additional columns
CREATE TABLE IF NOT EXISTS salaryregister (
    person_no        VARCHAR(100) NOT NULL,
    employee_name    TEXT,
    designation      TEXT,
    month_year       DATE NOT NULL,
    personnel_area   VARCHAR(100) NOT NULL,
    year             INT NOT NULL,

    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (person_no, personnel_area, month_year),
    INDEX idx_salary_personnel_area (personnel_area),
    INDEX idx_salary_year (year)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Verify tables created
SHOW TABLES;

-- Show structure of employee_master
DESCRIBE employee_master;
