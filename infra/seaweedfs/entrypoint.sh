#!/bin/sh
set -eu

if [ -z "${S3_ACCESS_KEY_ID:-}" ] || [ -z "${S3_SECRET_ACCESS_KEY:-}" ]; then
  echo "ERROR: S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be set." >&2
  exit 1
fi

cat <<EOF > /tmp/s3.json
{
  "identities": [
    {
      "name": "lakehouse_admin",
      "credentials": [
        {
          "accessKey": "${S3_ACCESS_KEY_ID}",
          "secretKey": "${S3_SECRET_ACCESS_KEY}"
        }
      ],
      "actions": [
        "Admin",
        "Read",
        "List",
        "Tagging",
        "Write"
      ]
    }
  ]
}
EOF

exec weed server \
  -dir=/data \
  -ip=seaweedfs \
  -ip.bind=0.0.0.0 \
  -master.volumeSizeLimitMB=256 \
  -volume.max=10 \
  -filer \
  -s3 \
  -s3.port=8333 \
  -s3.config=/tmp/s3.json \
  -s3.allowEmptyFolder=true
