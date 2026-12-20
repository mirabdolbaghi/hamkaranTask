CREATE SCHEMA identity;

CREATE TABLE identity.users (
    id int PRIMARY KEY,
    username text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('sales_expert', 'analyst')),
    branch text NOT NULL,
    display_name text NOT NULL,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE identity.sessions (
    token_hash text PRIMARY KEY,
    user_id int NOT NULL REFERENCES identity.users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);

CREATE INDEX sessions_user_id_idx ON identity.sessions(user_id);
CREATE INDEX sessions_expires_at_idx ON identity.sessions(expires_at);

-- Demo accounts (passwords: demo1-erp, demo2-erp, demo3-erp; scrypt hashes).
INSERT INTO identity.users (id, username, password_hash, role, branch, display_name) VALUES
(1, 'user1', 'scrypt$16384$8$1$4BBT1duvG6ju5gdqpXuL/A==$V8ZCdQaRDV6mSx1IvvCjvzrGljIBx/mEiaMjjnJaVIY=', 'sales_expert', 'تهران', 'کارشناس فروش تهران'),
(2, 'user2', 'scrypt$16384$8$1$tlwb97gV64hzKgUcpWFecA==$xBNue8zFZZIFLYhyCwz0s4EgwRc9U6hg/HGrLRYRMAQ=', 'analyst', 'تهران', 'تحلیلگر تهران'),
(3, 'user3', 'scrypt$16384$8$1$hgMbKcOfkBemj0dCbUkYxw==$F0jwNaTEPNlMGVUckhxrdi3uOL/qz6YwlnM1BaEM6m0=', 'sales_expert', 'اصفهان', 'کارشناس فروش اصفهان');
