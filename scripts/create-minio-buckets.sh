#!/bin/sh
# Create Minio buckets if they don't exist. Run after Minio is up (e.g. from docker-compose).
set -e

MINIO_HOST="${MINIO_HOST:-minio}"
MINIO_PORT="${MINIO_PORT:-9000}"
MINIO_USER="${MINIO_USER:-minioadmin}"
MINIO_PASSWORD="${MINIO_PASSWORD:-minioadmin}"
MINIO_ALIAS="${MINIO_ALIAS:-myminio}"
BUCKETS="${MINIO_BUCKETS:-books diary}"

endpoint="http://${MINIO_HOST}:${MINIO_PORT}"

echo "Waiting for Minio at ${endpoint}..."
until mc alias set "${MINIO_ALIAS}" "${endpoint}" "${MINIO_USER}" "${MINIO_PASSWORD}" 2>/dev/null; do
  echo "Minio not ready, retry in 2s..."
  sleep 2
done

echo "Creating buckets: ${BUCKETS}"
for bucket in $BUCKETS; do
  mc mb --ignore-existing "${MINIO_ALIAS}/${bucket}" && echo "  Created or already exists: ${bucket}"
done

# Diary bucket: public read for diary images and character avatars (served via /storage proxy)
echo "Setting diary bucket to public download..."
mc anonymous set download "${MINIO_ALIAS}/diary" && echo "  diary: public download enabled"

echo "Minio buckets ready."
