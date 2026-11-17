// kyykka.app Azure infrastructure (kyykka-docs/azure-deployment.md). Deployed with infra/deploy.sh,
// which generates the passwords on the first run and reads them back from Key Vault afterwards.

param location string = resourceGroup().location

@description('Object id of the person running the deployment; gets Key Vault secret access.')
param deployerPrincipalId string

@description('Recipient of the budget alerts. Passed at deploy time, not stored in the repo.')
param alertEmail string
param monthlyBudgetUsd int = 30
@description('First day of the month the budget starts; must not change after creation.')
param budgetStartDate string

@description('false on the very first run, before an image has been pushed to the registry.')
param deployApps bool = true
param stagingImage string = ''
param prodImage string = ''
param stagingCustomDomains array = []
param prodCustomDomains array = []
param prodMinReplicas int = 0
@description('Availability zone of the database server (1, 2 or 3; empty: Azure picks). Fixed after creation.')
param postgresZone string = ''

param githubRepository string = 'Polytekninen-Willimiesklubi/kyykka-app'

@secure()
param pgAdminPassword string
@secure()
param stagingDbPassword string
@secure()
param prodDbPassword string
@secure()
param stagingAdminPassword string
@secure()
param prodAdminPassword string
@secure()
param stagingJwtSecret string
@secure()
param prodJwtSecret string

var suffix = uniqueString(resourceGroup().id)
var pgAdminLogin = 'kyykkaadmin'
var environments = [
  {
    key: 'staging'
    database: 'kyykka_staging'
    dbPassword: stagingDbPassword
    adminPassword: stagingAdminPassword
    jwtSecret: stagingJwtSecret
  }
  {
    key: 'prod'
    database: 'kyykka_prod'
    dbPassword: prodDbPassword
    adminPassword: prodAdminPassword
    jwtSecret: prodJwtSecret
  }
]

var roles = {
  acrPull: '7f951dda-4ed3-4680-a7ca-43fe172d538d'
  acrPush: '8311e382-0749-4cb8-b61a-304f252e45ec'
  contributor: 'b24988ac-6180-42a0-ab88-20f7382dd24c'
  keyVaultSecretsOfficer: 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  managedIdentityOperator: 'f1a07417-d97a-45cb-824c-7a7467783830'
}

// --- Logs -------------------------------------------------------------------------------------

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-kyykka'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.5') }
  }
}

// --- Network: the database has no public address; only the container apps reach it ----------

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'vnet-kyykka'
  location: location
  properties: {
    addressSpace: { addressPrefixes: ['10.40.0.0/16'] }
    subnets: [
      {
        name: 'snet-apps'
        properties: {
          addressPrefix: '10.40.0.0/23'
          delegations: [
            { name: 'apps', properties: { serviceName: 'Microsoft.App/environments' } }
          ]
        }
      }
      {
        name: 'snet-db'
        properties: {
          addressPrefix: '10.40.2.0/24'
          delegations: [
            { name: 'db', properties: { serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers' } }
          ]
        }
      }
    ]
  }
}

resource dbDnsZone 'Microsoft.Network/privateDnsZones@2024-06-01' = {
  name: 'kyykka.private.postgres.database.azure.com'
  location: 'global'
}

resource dbDnsLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = {
  parent: dbDnsZone
  name: 'vnet-kyykka'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: { id: vnet.id }
  }
}

// --- Database: one server, a database and a login role per environment ---------------------

resource postgres 'Microsoft.DBforPostgreSQL/flexibleServers@2025-08-01' = {
  name: 'psql-kyykka-${suffix}'
  location: location
  sku: { name: 'Standard_B1ms', tier: 'Burstable' }
  properties: {
    // Empty: Azure picks a zone with capacity. The region is Norway East because Sweden Central
    // had no Burstable capacity (SkuNotAvailable, confirmed by Microsoft on 2026-11-17).
    availabilityZone: empty(postgresZone) ? null : postgresZone
    version: '18'
    administratorLogin: pgAdminLogin
    administratorLoginPassword: pgAdminPassword
    authConfig: { passwordAuth: 'Enabled', activeDirectoryAuth: 'Disabled' }
    storage: { storageSizeGB: 32, autoGrow: 'Disabled' }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
    network: {
      publicNetworkAccess: 'Disabled'
      delegatedSubnetResourceId: '${vnet.id}/subnets/snet-db'
      privateDnsZoneArmResourceId: dbDnsZone.id
    }
  }
  dependsOn: [dbDnsLink]
}

resource databases 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2025-08-01' = [
  for env in environments: {
    parent: postgres
    name: env.database
    properties: { charset: 'UTF8', collation: 'en_US.utf8' }
  }
]

// --- Secrets --------------------------------------------------------------------------------

resource keyVault 'Microsoft.KeyVault/vaults@2024-11-01' = {
  name: 'kv-kyykka-${suffix}'
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
  }
}

resource pgAdminSecret 'Microsoft.KeyVault/vaults/secrets@2024-11-01' = {
  parent: keyVault
  name: 'pg-admin-password'
  properties: { value: pgAdminPassword }
}

resource dbPasswordSecrets 'Microsoft.KeyVault/vaults/secrets@2024-11-01' = [
  for env in environments: {
    parent: keyVault
    name: '${env.key}-db-password'
    properties: { value: env.dbPassword }
  }
]

// The passwords are hex, so they need no escaping in the connection string. TLS is enforced
// by the server (require_secure_transport) and negotiated by default by both drivers.
resource dsnSecrets 'Microsoft.KeyVault/vaults/secrets@2024-11-01' = [
  for env in environments: {
    parent: keyVault
    name: '${env.key}-pg-dsn'
    properties: {
      value: 'postgresql://kyykka_${env.key}:${env.dbPassword}@${postgres.properties.fullyQualifiedDomainName}:5432/${env.database}'
    }
  }
]

resource adminPasswordSecrets 'Microsoft.KeyVault/vaults/secrets@2024-11-01' = [
  for env in environments: {
    parent: keyVault
    name: '${env.key}-admin-password'
    properties: { value: env.adminPassword }
  }
]

resource jwtSecrets 'Microsoft.KeyVault/vaults/secrets@2024-11-01' = [
  for env in environments: {
    parent: keyVault
    name: '${env.key}-jwt-secret'
    properties: { value: env.jwtSecret }
  }
]

resource deployerSecretsOfficer 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: keyVault
  name: guid(keyVault.id, deployerPrincipalId, roles.keyVaultSecretsOfficer)
  properties: {
    principalId: deployerPrincipalId
    principalType: 'User'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsOfficer)
  }
}

// --- Images and uploads ---------------------------------------------------------------------

resource registry 'Microsoft.ContainerRegistry/registries@2025-04-01' = {
  name: 'acrkyykka${suffix}'
  location: location
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource storage 'Microsoft.Storage/storageAccounts@2024-01-01' = {
  name: 'stkyykka${suffix}'
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    supportsHttpsTrafficOnly: true
  }
}

resource fileService 'Microsoft.Storage/storageAccounts/fileServices@2024-01-01' = {
  parent: storage
  name: 'default'
}

resource staticShares 'Microsoft.Storage/storageAccounts/fileServices/shares@2024-01-01' = [
  for env in environments: {
    parent: fileService
    name: 'static-${env.key}'
    properties: { shareQuota: 5 }
  }
]

// --- Identities -----------------------------------------------------------------------------

// Used by the container apps to pull images and read their secrets.
resource appIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-kyykka-app'
  location: location
}

resource appAcrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: registry
  name: guid(registry.id, appIdentity.id, roles.acrPull)
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPull)
  }
}

resource appSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: keyVault
  name: guid(keyVault.id, appIdentity.id, roles.keyVaultSecretsUser)
  properties: {
    principalId: appIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.keyVaultSecretsUser)
  }
}

// Used by GitHub Actions (OIDC, no stored secret) from the main branch only: push images and
// update the two container apps. It cannot touch the database, Key Vault or the network.
resource githubIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-kyykka-github'
  location: location
}

resource githubFederation 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = {
  parent: githubIdentity
  name: 'github-main'
  properties: {
    issuer: 'https://token.actions.githubusercontent.com'
    subject: 'repo:${githubRepository}:ref:refs/heads/main'
    audiences: ['api://AzureADTokenExchange']
  }
}

resource githubAcrPush 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: registry
  name: guid(registry.id, githubIdentity.id, roles.acrPush)
  properties: {
    principalId: githubIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.acrPush)
  }
}

// Updating an app that uses the app identity requires permission to assign that identity.
resource githubIdentityOperator 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: appIdentity
  name: guid(appIdentity.id, githubIdentity.id, roles.managedIdentityOperator)
  properties: {
    principalId: githubIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.managedIdentityOperator)
  }
}

// Updating an app also requires joining its environment; Contributor on the environment would
// allow deleting it, so a narrow custom role is used instead.
resource environmentJoinRole 'Microsoft.Authorization/roleDefinitions@2022-04-01' = {
  name: guid(resourceGroup().id, 'kyykka-environment-join')
  properties: {
    roleName: 'Kyykka Container Apps environment join (${resourceGroup().name})'
    description: 'Read a Container Apps environment and deploy apps into it.'
    assignableScopes: [resourceGroup().id]
    permissions: [
      {
        actions: [
          'Microsoft.App/managedEnvironments/read'
          'Microsoft.App/managedEnvironments/join/action'
        ]
      }
    ]
  }
}

resource githubEnvironmentJoin 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: containerEnv
  name: guid(containerEnv.id, githubIdentity.id, 'environment-join')
  properties: {
    principalId: githubIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: environmentJoinRole.id
  }
}

// --- Container Apps -------------------------------------------------------------------------

resource containerEnv 'Microsoft.App/managedEnvironments@2025-07-01' = {
  name: 'cae-kyykka'
  location: location
  properties: {
    workloadProfiles: [{ name: 'Consumption', workloadProfileType: 'Consumption' }]
    vnetConfiguration: {
      infrastructureSubnetId: '${vnet.id}/subnets/snet-apps'
      internal: false
    }
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource envStorages 'Microsoft.App/managedEnvironments/storages@2025-07-01' = [
  for (env, i) in environments: {
    parent: containerEnv
    name: 'static-${env.key}'
    properties: {
      azureFile: {
        accountName: storage.name
        accountKey: storage.listKeys().keys[0].value
        shareName: staticShares[i].name
        accessMode: 'ReadWrite'
      }
    }
  }
]

module stagingApp 'app.bicep' = if (deployApps) {
  name: 'app-staging'
  params: {
    name: 'kyykka-staging'
    location: location
    environmentId: containerEnv.id
    identityId: appIdentity.id
    registryServer: registry.properties.loginServer
    image: stagingImage
    keyVaultUri: keyVault.properties.vaultUri
    envKey: 'staging'
    staticStorageName: envStorages[0].name
    publicOrigin: 'https://staging.kyykka.app'
    customDomains: stagingCustomDomains
    testEnvironment: true
  }
  dependsOn: [appAcrPull, appSecretsUser, dsnSecrets, adminPasswordSecrets, jwtSecrets, databases]
}

module prodApp 'app.bicep' = if (deployApps) {
  name: 'app-prod'
  params: {
    name: 'kyykka-prod'
    location: location
    environmentId: containerEnv.id
    identityId: appIdentity.id
    registryServer: registry.properties.loginServer
    image: prodImage
    keyVaultUri: keyVault.properties.vaultUri
    envKey: 'prod'
    staticStorageName: envStorages[1].name
    publicOrigin: 'https://kyykka.app'
    minReplicas: prodMinReplicas
    customDomains: prodCustomDomains
  }
  dependsOn: [appAcrPull, appSecretsUser, dsnSecrets, adminPasswordSecrets, jwtSecrets, databases]
}

resource stagingAppResource 'Microsoft.App/containerApps@2025-07-01' existing = if (deployApps) {
  name: 'kyykka-staging'
  dependsOn: [stagingApp]
}

resource prodAppResource 'Microsoft.App/containerApps@2025-07-01' existing = if (deployApps) {
  name: 'kyykka-prod'
  dependsOn: [prodApp]
}

resource githubStagingContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployApps) {
  scope: stagingAppResource
  name: guid(resourceGroup().id, 'kyykka-staging', githubIdentity.id, roles.contributor)
  properties: {
    principalId: githubIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor)
  }
}

resource githubProdContributor 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (deployApps) {
  scope: prodAppResource
  name: guid(resourceGroup().id, 'kyykka-prod', githubIdentity.id, roles.contributor)
  properties: {
    principalId: githubIdentity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roles.contributor)
  }
}

// One-off job that creates the per-environment login roles and hands each database to its role.
// Runs inside the network (the database has no public address): az containerapp job start.
// Idempotent: rerunning it resets the role passwords to the ones in Key Vault.
resource dbInitJob 'Microsoft.App/jobs@2025-07-01' = {
  name: 'job-kyykka-dbinit'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${appIdentity.id}': {} }
  }
  properties: {
    environmentId: containerEnv.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Manual'
      replicaTimeout: 300
      replicaRetryLimit: 0
      manualTriggerConfig: { parallelism: 1, replicaCompletionCount: 1 }
      secrets: [
        {
          name: 'pg-admin-password'
          keyVaultUrl: '${keyVault.properties.vaultUri}secrets/pg-admin-password'
          identity: appIdentity.id
        }
        {
          name: 'staging-db-password'
          keyVaultUrl: '${keyVault.properties.vaultUri}secrets/staging-db-password'
          identity: appIdentity.id
        }
        {
          name: 'prod-db-password'
          keyVaultUrl: '${keyVault.properties.vaultUri}secrets/prod-db-password'
          identity: appIdentity.id
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'dbinit'
          image: 'docker.io/library/postgres:18-alpine'
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'PGHOST', value: postgres.properties.fullyQualifiedDomainName }
            { name: 'PGUSER', value: pgAdminLogin }
            { name: 'PGDATABASE', value: 'postgres' }
            { name: 'PGSSLMODE', value: 'require' }
            { name: 'PGPASSWORD', secretRef: 'pg-admin-password' }
            { name: 'STAGING_DB_PASSWORD', secretRef: 'staging-db-password' }
            { name: 'PROD_DB_PASSWORD', secretRef: 'prod-db-password' }
          ]
          command: ['/bin/sh', '-c', loadTextContent('dbinit.sh')]
        }
      ]
    }
  }
  dependsOn: [appSecretsUser, pgAdminSecret, dbPasswordSecrets, databases]
}

// --- Budget alert ---------------------------------------------------------------------------

resource budget 'Microsoft.Consumption/budgets@2023-05-01' = {
  name: 'budget-kyykka'
  properties: {
    category: 'Cost'
    amount: monthlyBudgetUsd
    timeGrain: 'Monthly'
    timePeriod: { startDate: budgetStartDate }
    notifications: {
      actual50: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 50
        thresholdType: 'Actual'
        contactEmails: [alertEmail]
      }
      actual90: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 90
        thresholdType: 'Actual'
        contactEmails: [alertEmail]
      }
      forecast100: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 100
        thresholdType: 'Forecasted'
        contactEmails: [alertEmail]
      }
    }
  }
}

output keyVaultName string = keyVault.name
output registryName string = registry.name
output registryServer string = registry.properties.loginServer
output githubClientId string = githubIdentity.properties.clientId
output environmentStaticIp string = containerEnv.properties.staticIp
output environmentDomainVerificationId string = containerEnv.properties.customDomainConfiguration.customDomainVerificationId
output stagingFqdn string = stagingApp.?outputs.fqdn ?? ''
output prodFqdn string = prodApp.?outputs.fqdn ?? ''
