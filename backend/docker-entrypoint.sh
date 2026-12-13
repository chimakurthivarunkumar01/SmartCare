#!/bin/sh
set -eu

read_secret() {
  variable_name="$1"
  secret_file="$2"
  if [ -f "$secret_file" ]; then
    if [ -z "$(printenv "$variable_name" 2>/dev/null || true)" ]; then
      export "$variable_name=$(cat "$secret_file")"
    fi
  fi
}

read_secret POSTGRES_PASSWORD /run/secrets/postgres_password
read_secret JWT_SECRET /run/secrets/jwt_secret
read_secret LLM_API_KEY /run/secrets/llm_api_key
read_secret EMAIL_API_KEY /run/secrets/email_api_key
read_secret SMS_API_KEY /run/secrets/sms_api_key
read_secret PAYPAL_CLIENT_ID /run/secrets/paypal_client_id
read_secret PAYPAL_CLIENT_SECRET /run/secrets/paypal_client_secret
read_secret PAYER_CLIENT_ID /run/secrets/payer_client_id
read_secret PAYER_CLIENT_SECRET /run/secrets/payer_client_secret
read_secret OCR_API_KEY /run/secrets/ocr_api_key

if [ -n "${POSTGRES_PASSWORD:-}" ]; then
  export DATABASE_URL="postgresql+psycopg://smartcare:${POSTGRES_PASSWORD}@db:5432/smartcare"
fi

exec "$@"
