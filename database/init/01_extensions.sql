-- Enable UUID generation and cryptographic helpers in hermes_cloud
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
