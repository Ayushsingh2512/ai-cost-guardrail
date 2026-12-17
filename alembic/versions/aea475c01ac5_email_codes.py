"""Replace email links with browser-bound challenges and migrate identities."""

from alembic import op

revision = "aea475c01ac5"
down_revision = "f0b786da1922"


def upgrade():
    op.execute("""
    ALTER TABLE accounts ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();
    CREATE TABLE provider_identities (
      provider text NOT NULL CHECK(provider IN ('google','github')),
      subject text NOT NULL,
      account_id integer NOT NULL REFERENCES accounts ON DELETE CASCADE,
      PRIMARY KEY(provider,subject), UNIQUE(account_id,provider));
    INSERT INTO provider_identities SELECT 'github',github_id::text,id FROM accounts WHERE github_id IS NOT NULL AND verified;
    ALTER TABLE accounts DROP COLUMN github_id;
    DELETE FROM challenges;
    CREATE TABLE email_codes(
      binding text PRIMARY KEY, purpose text NOT NULL, address text NOT NULL,
      account_id integer REFERENCES accounts ON DELETE CASCADE,
      digest text NOT NULL, expires timestamptz NOT NULL,
      remaining smallint NOT NULL DEFAULT 5 CHECK(remaining BETWEEN 0 AND 5),
      UNIQUE(address,purpose));
    CREATE INDEX email_codes_expiry ON email_codes(expires);
    CREATE INDEX email_codes_owner ON email_codes(account_id);
    """)


def downgrade():
    op.execute("""
    ALTER TABLE accounts ADD COLUMN github_id bigint UNIQUE;
    UPDATE accounts a SET github_id=p.subject::bigint FROM provider_identities p WHERE p.provider='github' AND a.id=p.account_id;
    DROP TABLE email_codes,provider_identities;
    ALTER TABLE accounts DROP COLUMN created_at;
    """)
