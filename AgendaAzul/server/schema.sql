CREATE TABLE IF NOT EXISTS customers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  phone text UNIQUE NOT NULL,
  created timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS bookings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  customer uuid NOT NULL REFERENCES customers(id),
  created timestamptz NOT NULL DEFAULT now(),
  scheduled timestamptz NOT NULL,
  price int NOT NULL CHECK (price in (6000,7000,7500)),
  paid timestamptz,
  state text NOT NULL CHECK (state IN
    ('unpaid','form','ready','linked','sending','sent','failed','uncertain','cancelled','expired')),
  form_hash text UNIQUE,
  pair_hash text UNIQUE,
  agent_hash text UNIQUE,
  group_name text,
  mode text CHECK (mode in ('closed','ok','clock')),
  guide bigint,
  trigger_text text,
  body text,
  consent timestamptz,
  pulse timestamptz,
  claimed timestamptz,
  finished timestamptz,
  reason text,
  position int CHECK (position > 0),
  refund int NOT NULL DEFAULT 0 CHECK (refund BETWEEN 0 AND price),
  returned timestamptz,
  CHECK(state IN ('unpaid','cancelled','expired') OR paid IS NOT NULL),
  CHECK(state NOT IN ('ready','linked','sending','sent') OR consent IS NOT NULL)
);

CREATE UNIQUE INDEX IF NOT EXISTS reserve_once ON bookings(customer,scheduled) WHERE state <> 'cancelled';
CREATE INDEX IF NOT EXISTS by_day ON bookings(scheduled);
CREATE INDEX IF NOT EXISTS by_phase ON bookings(state,scheduled);

CREATE TABLE IF NOT EXISTS admin_sessions (
  digest text PRIMARY KEY,
  expires timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (at timestamptz NOT NULL DEFAULT now());

CREATE TABLE IF NOT EXISTS events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  booking uuid REFERENCES bookings(id),
  at timestamptz NOT NULL DEFAULT now(),
  action text NOT NULL
);
CREATE INDEX IF NOT EXISTS by_booking ON events(booking,at);

ALTER TABLE bookings ADD COLUMN IF NOT EXISTS identity_at timestamptz;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS visitor_name text;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS whatsapp text;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS unit_name text;

ALTER TABLE bookings ADD COLUMN IF NOT EXISTS delivery text NOT NULL DEFAULT 'managed'
  CHECK(delivery IN ('local','manual','managed'));

ALTER TABLE bookings ADD COLUMN IF NOT EXISTS session_enc text;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS session_phone text;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS session_at timestamptz;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS chat_id bigint;
ALTER TABLE bookings ADD COLUMN IF NOT EXISTS access_hash bigint;

CREATE TABLE IF NOT EXISTS visit_login (
  proof_hash text PRIMARY KEY,
  stage text NOT NULL CHECK(stage IN ('pending','confirmed')),
  booking uuid NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
  link_hash text NOT NULL,
  expires timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS login_expiration ON visit_login(expires);
CREATE INDEX IF NOT EXISTS login_reservation ON visit_login(booking);

-- Contas pessoais do administrador: independentes dos pagamentos e reservas.
CREATE TABLE IF NOT EXISTS telegram_accounts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  telegram_id bigint UNIQUE NOT NULL,
  phone text NOT NULL,
  name text NOT NULL,
  session_enc text,
  connected_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS personal_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id uuid NOT NULL REFERENCES telegram_accounts(id),
  scheduled timestamptz NOT NULL,
  chat_id bigint NOT NULL,
  access_hash bigint,
  group_name text NOT NULL,
  body text NOT NULL,
  mode text NOT NULL CHECK (mode IN ('clock','ok','closed')),
  guide bigint,
  trigger_text text,
  state text NOT NULL DEFAULT 'linked'
    CHECK(state IN ('linked','sending','sent','failed','uncertain','cancelled')),
  created timestamptz NOT NULL DEFAULT now(),
  claimed timestamptz,
  finished timestamptz,
  reason text,
  CHECK(mode <> 'ok' OR (guide IS NOT NULL AND trigger_text IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS personal_due ON personal_messages(state, scheduled);
CREATE INDEX IF NOT EXISTS personal_account ON personal_messages(account_id, scheduled);

CREATE TABLE IF NOT EXISTS telegram_groups (
  account_id uuid NOT NULL REFERENCES telegram_accounts(id) ON DELETE CASCADE,
  chat_id bigint NOT NULL,
  name text NOT NULL,
  access_hash bigint,
  PRIMARY KEY(account_id, chat_id)
);
