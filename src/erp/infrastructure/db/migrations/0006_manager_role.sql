-- Manager role with permission to control the agent's behavior.
SET search_path = public;

ALTER TABLE identity.users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE identity.users ADD CONSTRAINT users_role_check
    CHECK (role IN ('sales_expert', 'analyst', 'manager'));

-- Demo manager account (password: demo4-erp; scrypt hash).
INSERT INTO identity.users (id, username, password_hash, role, branch, display_name) VALUES
(4, 'user4', 'scrypt$16384$8$1$gBCUYHFs8oxSc5lf+ugwVg==$MgiEU+53TBENSRRIwi500IyjayAG2o9AZ8+EueF8Flc=', 'manager', 'تهران', 'مدیر تهران');
