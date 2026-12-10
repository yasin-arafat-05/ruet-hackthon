#!/usr/bin/env bash
# Run ONCE on the server, before the first `docker compose up -d`.
# nginx.conf references the certificate, so nginx cannot start until it exists:
# we get it with certbot in standalone mode (port 80 must be free).
set -euo pipefail
cd "$(dirname "$0")/.."

# shellcheck disable=SC1091
[ -f .env ] && set -a && . ./.env && set +a
DOMAIN="${DOMAIN:-yasin.eastasia.cloudapp.azure.com}"
: "${LETSENCRYPT_EMAIL:?set LETSENCRYPT_EMAIL in .env}"

mkdir -p certbot/conf certbot/www

if [ -f "certbot/conf/live/$DOMAIN/fullchain.pem" ]; then
  echo "Certificate for $DOMAIN already exists, nothing to do."
  exit 0
fi

docker compose stop nginx 2>/dev/null || true
docker run --rm -p 80:80 \
  -v "$PWD/certbot/conf:/etc/letsencrypt" \
  -v "$PWD/certbot/www:/var/www/certbot" \
  certbot/certbot certonly --standalone \
  -d "$DOMAIN" --email "$LETSENCRYPT_EMAIL" --agree-tos --no-eff-email --non-interactive

echo "Done. Now: docker compose up -d"
