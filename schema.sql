
CREATE TABLE Users (
    user_id INTEGER PRIMARY KEY,
    external_id VARCHAR(64) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL,
    birth_date DATE NOT NULL,
    region VARCHAR(80) NOT NULL,
    phone VARCHAR(32) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('Client', 'Developer'))
);

CREATE TABLE CreditProducts (
    product_id INTEGER PRIMARY KEY,
    category VARCHAR(80) NOT NULL,
    product_name VARCHAR(120) NOT NULL,
    annual_rate DECIMAL(5,2) NOT NULL,
    commission_rate DECIMAL(6,4) NOT NULL,
    min_score INTEGER NOT NULL
);

CREATE TABLE Applications (
    application_id VARCHAR(64) PRIMARY KEY,
    user_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    requested_amount DECIMAL(14,2) NOT NULL,
    approved_limit DECIMAL(14,2) DEFAULT 0,
    credit_score INTEGER NOT NULL,
    ip_risk_level VARCHAR(16) NOT NULL CHECK (ip_risk_level IN ('low', 'medium', 'high')),
    status VARCHAR(20) NOT NULL CHECK (status IN ('New', 'Validated', 'Approved', 'Rejected')),
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (user_id) REFERENCES Users(user_id),
    FOREIGN KEY (product_id) REFERENCES CreditProducts(product_id)
);

CREATE TABLE TransactionLogs (
    log_id INTEGER PRIMARY KEY,
    application_id VARCHAR(64) NOT NULL,
    operation_type VARCHAR(60) NOT NULL,
    commission_amount DECIMAL(14,2) NOT NULL,
    message VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (application_id) REFERENCES Applications(application_id)
);

CREATE TABLE audit_payloads (
    id INTEGER PRIMARY KEY,
    application_id VARCHAR(64) NOT NULL UNIQUE,
    payload_json TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (application_id) REFERENCES Applications(application_id)
);

CREATE INDEX idx_app_credit_score ON Applications(credit_score);
CREATE INDEX idx_audit_bki_score
ON audit_payloads(json_extract(payload_json, '$.scoring_results.bki_history.score_value'));


SELECT p.category, SUM(a.approved_limit) AS issued_total
FROM CreditProducts p
JOIN Applications a ON a.product_id = p.product_id
WHERE a.status = 'Approved'
  AND substr(a.created_at, 1, 4) = strftime('%Y', 'now')
GROUP BY p.category
HAVING SUM(a.approved_limit) > (
    SELECT AVG(product_total)
    FROM (
        SELECT COALESCE(SUM(a2.approved_limit), 0) AS product_total
        FROM CreditProducts p2
        LEFT JOIN Applications a2
          ON a2.product_id = p2.product_id
         AND a2.status = 'Approved'
         AND substr(a2.created_at, 1, 4) = strftime('%Y', 'now')
        GROUP BY p2.product_id
    )
);
