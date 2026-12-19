CREATE TABLE IF NOT EXISTS employee_leave (
    employee_id VARCHAR(4) PRIMARY KEY CHECK (employee_id ~ '^E[0-9]{3}$'),
    annual_leave_days INTEGER NOT NULL CHECK (annual_leave_days >= 0),
    sick_leave_days INTEGER NOT NULL CHECK (sick_leave_days >= 0)
);

INSERT INTO employee_leave (employee_id, annual_leave_days, sick_leave_days) VALUES
    ('E102', 12, 10),
    ('E103', 7, 10),
    ('E104', 18, 8)
ON CONFLICT (employee_id) DO NOTHING;
