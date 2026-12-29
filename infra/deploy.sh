#!/usr/bin/env bash
# Deploys infra/main.bicep to rg-kyykka (kyykka-docs/azure-deployment.md).
#
#   ALERT_EMAIL=... infra/deploy.sh                    # normal run: keeps images and domains
#   ALERT_EMAIL=... DEPLOY_APPS=false infra/deploy.sh  # first run, before any image exists
#   ALERT_EMAIL=... IMAGE=<registry>/kyykka-app:<tag> infra/deploy.sh   # first run with apps
#
# Passwords are generated on the first run and read back from Key Vault on later runs, so a
# rerun never changes them. They are passed in a temporary parameters file, never printed.
set -euo pipefail

: "${ALERT_EMAIL:?Set ALERT_EMAIL to the budget alert recipient}"
RESOURCE_GROUP=rg-kyykka
# Norway East: Sweden Central had no Burstable PostgreSQL capacity (Microsoft, 2026-11-17).
LOCATION=norwayeast
DEPLOY_APPS=${DEPLOY_APPS:-true}
cd "$(dirname "$0")"

for provider in Microsoft.App Microsoft.ContainerRegistry Microsoft.DBforPostgreSQL \
  Microsoft.KeyVault Microsoft.ManagedIdentity Microsoft.Network Microsoft.OperationalInsights \
  Microsoft.Storage Microsoft.Consumption; do
  az provider register --namespace "$provider" --wait --output none
done
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" --output none

KEY_VAULT=$(az keyvault list --resource-group "$RESOURCE_GROUP" --query "[0].name" -o tsv)

existing_or_new_secret() {
  local value=""
  if [ -n "$KEY_VAULT" ]; then
    value=$(az keyvault secret show --vault-name "$KEY_VAULT" --name "$1" --query value -o tsv 2>/dev/null || true)
  fi
  if [ -z "$value" ]; then value=$(openssl rand -hex 24); fi
  printf '%s' "$value"
}

app_property() {
  az containerapp show --resource-group "$RESOURCE_GROUP" --name "$1" --query "$2" -o "${3:-tsv}" 2>/dev/null || true
}

image_for() {
  local image
  image=$(app_property "$1" "properties.template.containers[0].image")
  printf '%s' "${image:-${IMAGE:-}}"
}

custom_domains_for() {
  local domains
  domains=$(app_property "$1" "properties.configuration.ingress.customDomains" json)
  if [ -z "$domains" ] || [ "$domains" = "null" ]; then domains='[]'; fi
  printf '%s' "$domains"
}

# The zone of an existing server cannot change; POSTGRES_ZONE only matters on creation. Empty
# (the default) lets Azure pick a zone that has capacity.
EXISTING_ZONE=$(az postgres flexible-server list --resource-group "$RESOURCE_GROUP" --query "[0].availabilityZone" -o tsv 2>/dev/null || true)
POSTGRES_ZONE=${EXISTING_ZONE:-${POSTGRES_ZONE:-}}

# Keep what the "tuotanto päälle tai pois" workflow has set, unless given explicitly.
PROD_MIN_REPLICAS=${PROD_MIN_REPLICAS:-$(app_property kyykka-prod properties.template.scale.minReplicas)}
PROD_MIN_REPLICAS=${PROD_MIN_REPLICAS:-0}

STAGING_IMAGE=$(image_for kyykka-staging)
PROD_IMAGE=$(image_for kyykka-prod)
if [ "$DEPLOY_APPS" = true ] && { [ -z "$STAGING_IMAGE" ] || [ -z "$PROD_IMAGE" ]; }; then
  echo "No image yet: run with DEPLOY_APPS=false, push an image, then rerun with IMAGE=..." >&2
  exit 1
fi

# The budget start date cannot change after creation.
SUBSCRIPTION_ID=$(az account show --query id -o tsv)
BUDGET_START=$(az rest --method get \
  --url "https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RESOURCE_GROUP/providers/Microsoft.Consumption/budgets/budget-kyykka?api-version=2023-05-01" \
  --query "properties.timePeriod.startDate" -o tsv 2>/dev/null | cut -c1-10 || true)
BUDGET_START=${BUDGET_START:-$(date -u +%Y-%m-01)}

PARAMS=$(mktemp)
chmod 600 "$PARAMS"
trap 'rm -f "$PARAMS"' EXIT
DEPLOYER_ID=$(az ad signed-in-user show --query id -o tsv)
STAGING_DOMAINS=$(custom_domains_for kyykka-staging)
PROD_DOMAINS=$(custom_domains_for kyykka-prod)
PG_ADMIN_PASSWORD=$(existing_or_new_secret pg-admin-password)
STAGING_DB_PASSWORD=$(existing_or_new_secret staging-db-password)
PROD_DB_PASSWORD=$(existing_or_new_secret prod-db-password)
STAGING_ADMIN_PASSWORD=$(existing_or_new_secret staging-admin-password)
PROD_ADMIN_PASSWORD=$(existing_or_new_secret prod-admin-password)
STAGING_JWT_SECRET=$(existing_or_new_secret staging-jwt-secret)
PROD_JWT_SECRET=$(existing_or_new_secret prod-jwt-secret)
export POSTGRES_ZONE DEPLOYER_ID ALERT_EMAIL BUDGET_START DEPLOY_APPS STAGING_IMAGE PROD_IMAGE STAGING_DOMAINS \
  PROD_DOMAINS PROD_MIN_REPLICAS PG_ADMIN_PASSWORD STAGING_DB_PASSWORD PROD_DB_PASSWORD \
  STAGING_ADMIN_PASSWORD PROD_ADMIN_PASSWORD STAGING_JWT_SECRET PROD_JWT_SECRET
python3 - "$PARAMS" <<'PY'
import json, os, sys

e = os.environ
values = {
    "deployerPrincipalId": e["DEPLOYER_ID"],
    "alertEmail": e["ALERT_EMAIL"],
    "budgetStartDate": e["BUDGET_START"],
    "deployApps": e["DEPLOY_APPS"] == "true",
    "stagingImage": e["STAGING_IMAGE"],
    "prodImage": e["PROD_IMAGE"],
    "stagingCustomDomains": json.loads(e["STAGING_DOMAINS"]),
    "prodCustomDomains": json.loads(e["PROD_DOMAINS"]),
    "prodMinReplicas": int(e["PROD_MIN_REPLICAS"]),
    "postgresZone": e["POSTGRES_ZONE"],
    "pgAdminPassword": e["PG_ADMIN_PASSWORD"],
    "stagingDbPassword": e["STAGING_DB_PASSWORD"],
    "prodDbPassword": e["PROD_DB_PASSWORD"],
    "stagingAdminPassword": e["STAGING_ADMIN_PASSWORD"],
    "prodAdminPassword": e["PROD_ADMIN_PASSWORD"],
    "stagingJwtSecret": e["STAGING_JWT_SECRET"],
    "prodJwtSecret": e["PROD_JWT_SECRET"],
}
with open(sys.argv[1], "w") as f:
    json.dump(
        {
            "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
            "contentVersion": "1.0.0.0",
            "parameters": {key: {"value": value} for key, value in values.items()},
        },
        f,
    )
PY

az deployment group create \
  --resource-group "$RESOURCE_GROUP" \
  --name "kyykka-$(date -u +%Y%m%d%H%M%S)" \
  --template-file main.bicep \
  --parameters "@$PARAMS" \
  --query properties.outputs -o json
