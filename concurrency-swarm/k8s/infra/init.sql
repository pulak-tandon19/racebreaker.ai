-- Database schema bootstrap for the vulnerable target service
-- Wallets: user balances
CREATE TABLE IF NOT EXISTS wallets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(64) UNIQUE NOT NULL,
    balance NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Inventory: item stock quantities
CREATE TABLE IF NOT EXISTS inventory (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_id VARCHAR(64) UNIQUE NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    price NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Vouchers: one-time-use redemption codes
CREATE TABLE IF NOT EXISTS vouchers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(64) UNIQUE NOT NULL,
    value NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    redeemed BOOLEAN NOT NULL DEFAULT false,
    redeemed_by VARCHAR(64),
    redeemed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Ledger: append-only debit/credit log (source of truth for audit)
CREATE TABLE IF NOT EXISTS ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(64) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    type VARCHAR(16) NOT NULL CHECK (type IN ('debit', 'credit', 'redeem')),
    reference_id UUID,
    pod_name VARCHAR(128),
    trace_id VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Inventory reservations log (source of truth for inventory audit)
CREATE TABLE IF NOT EXISTS reservations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_id VARCHAR(64) NOT NULL,
    quantity INTEGER NOT NULL,
    pod_name VARCHAR(128),
    trace_id VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Voucher redemptions log (source of truth for voucher uniqueness audit)
CREATE TABLE IF NOT EXISTS redemptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(64) NOT NULL,
    user_id VARCHAR(64) NOT NULL,
    pod_name VARCHAR(128),
    trace_id VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_wallets_user_id ON wallets(user_id);
CREATE INDEX IF NOT EXISTS idx_inventory_item_id ON inventory(item_id);
CREATE INDEX IF NOT EXISTS idx_vouchers_code ON vouchers(code);
CREATE INDEX IF NOT EXISTS idx_ledger_user_id ON ledger(user_id);
CREATE INDEX IF NOT EXISTS idx_ledger_created_at ON ledger(created_at);
CREATE INDEX IF NOT EXISTS idx_reservations_item_id ON reservations(item_id);
CREATE INDEX IF NOT EXISTS idx_redemptions_code ON redemptions(code);

-- Seed data for testing
INSERT INTO wallets (user_id, balance) VALUES
    ('user-001', 1000.00),
    ('user-002', 500.00),
    ('user-003', 250.00)
ON CONFLICT (user_id) DO NOTHING;

INSERT INTO inventory (item_id, quantity, price) VALUES
    ('flash-sale-item-001', 10, 99.99),
    ('flash-sale-item-002', 5, 49.99),
    ('limited-edition-001', 1, 999.99)
ON CONFLICT (item_id) DO NOTHING;

INSERT INTO vouchers (code, value) VALUES
    ('WELCOME50', 50.00),
    ('FLASH25', 25.00),
    ('VIP100', 100.00)
ON CONFLICT (code) DO NOTHING;
