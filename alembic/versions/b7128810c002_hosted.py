"""Hosted accounts and organisation controls."""

from alembic import op

revision = "b7128810c002"
down_revision = "a593c7273588"


def upgrade():
    op.execute("""
    CREATE TABLE accounts(id serial PRIMARY KEY,email text UNIQUE NOT NULL,password_hash text,github_id bigint UNIQUE,verified boolean NOT NULL DEFAULT false);
    CREATE TABLE memberships(account_id int REFERENCES accounts ON DELETE CASCADE, tenant_id int REFERENCES tenants ON DELETE CASCADE, user_id int UNIQUE NOT NULL REFERENCES users ON DELETE CASCADE, role text NOT NULL CHECK(role IN ('owner','admin','member')),PRIMARY KEY(account_id,tenant_id));
    CREATE TABLE sessions(access text PRIMARY KEY,refresh text UNIQUE NOT NULL,account_id int REFERENCES accounts ON DELETE CASCADE,tenant_id int NOT NULL,expires timestamptz NOT NULL,until_at timestamptz NOT NULL,FOREIGN KEY(account_id,tenant_id) REFERENCES memberships ON DELETE CASCADE);
    CREATE TABLE challenges(token text PRIMARY KEY,account_id int REFERENCES accounts ON DELETE CASCADE,purpose text NOT NULL,expires timestamptz NOT NULL);
    CREATE TABLE gateway_keys(id serial PRIMARY KEY, tenant_id int REFERENCES tenants ON DELETE CASCADE,user_id int NOT NULL REFERENCES memberships(user_id) ON DELETE CASCADE,prefix text NOT NULL,digest text UNIQUE NOT NULL,last_used timestamptz);
    CREATE TABLE controls(tenant_id int PRIMARY KEY REFERENCES tenants ON DELETE CASCADE,provider bytea,thresholds int[] NOT NULL DEFAULT '{80,100}',plan text NOT NULL DEFAULT 'Free',customer text UNIQUE,subscription text UNIQUE,status text NOT NULL DEFAULT 'free',event_time bigint NOT NULL DEFAULT 0,period date DEFAULT date_trunc('month',now() at time zone 'UTC') NOT NULL,requests bigint DEFAULT 0 NOT NULL);
    CREATE TABLE stripe_events(id text PRIMARY KEY,created_at timestamptz DEFAULT now());
    CREATE TABLE audit(id bigserial PRIMARY KEY,tenant_id int REFERENCES tenants ON DELETE CASCADE,actor int,action text NOT NULL,created_at timestamptz DEFAULT now());
    CREATE TABLE alerts(tenant_id int REFERENCES tenants ON DELETE CASCADE,period date,threshold int,sent boolean DEFAULT false,PRIMARY KEY(tenant_id,period,threshold));
    ALTER TABLE usage_records ADD COLUMN finalized_at timestamptz;
    CREATE INDEX usage_period ON usage_records(tenant_id,created_at);
    """)


def downgrade():
    op.execute("""DROP INDEX usage_period;
    ALTER TABLE usage_records DROP COLUMN finalized_at;
    DROP TABLE alerts,audit,stripe_events,controls,gateway_keys,challenges,sessions,memberships,accounts;""")
