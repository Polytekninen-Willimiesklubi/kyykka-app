// One kyykka.app container app (staging or production). Called from main.bicep.

param name string
param location string
param environmentId string
param identityId string
param registryServer string
param image string
param keyVaultUri string
@description('Prefix of this app\'s Key Vault secrets, e.g. "prod" for prod-pg-dsn.')
param envKey string
@description('Azure Files share registered on the environment, mounted at /app/static (logos).')
param staticStorageName string
@description('Public origin for CORS_ORIGINS and BASE_URL, e.g. https://kyykka.app.')
param publicOrigin string
param minReplicas int = 0
@description('Custom domains already bound to the app (passed through so a redeploy keeps them).')
param customDomains array = []
@description('Staging: hidden from search engines and marked as a test environment in the UI.')
param testEnvironment bool = false

resource app 'Microsoft.App/containerApps@2025-07-01' = {
  name: name
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    environmentId: environmentId
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8400
        transport: 'auto'
        allowInsecure: false
        customDomains: customDomains
      }
      registries: [
        {
          server: registryServer
          identity: identityId
        }
      ]
      secrets: [
        {
          name: 'pg-dsn'
          keyVaultUrl: '${keyVaultUri}secrets/${envKey}-pg-dsn'
          identity: identityId
        }
        {
          name: 'admin-password'
          keyVaultUrl: '${keyVaultUri}secrets/${envKey}-admin-password'
          identity: identityId
        }
        {
          name: 'jwt-secret'
          keyVaultUrl: '${keyVaultUri}secrets/${envKey}-jwt-secret'
          identity: identityId
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'kyykka-app'
          image: image
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            { name: 'ENVIRONMENT', value: 'PRODUCTION' }
            { name: 'SERVE_FRONTEND', value: 'true' }
            { name: 'API_PREFIX', value: '/api' }
            { name: 'CORS_ORIGINS', value: publicOrigin }
            { name: 'BASE_URL', value: publicOrigin }
            // Container Apps ingress appends one X-Forwarded-For entry (see rate_limit.py).
            { name: 'TRUSTED_PROXY_HOPS', value: '1' }
            { name: 'ADMIN_EMAIL', value: 'powilainen' }
            { name: 'ADMIN_PASSWORD', secretRef: 'admin-password' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'PG_DSN', secretRef: 'pg-dsn' }
            { name: 'TEST_ENVIRONMENT', value: testEnvironment ? 'true' : 'false' }
          ]
          probes: [
            {
              // Migrations run on startup, so allow up to 5 minutes.
              type: 'Startup'
              httpGet: { path: '/api/ping', port: 8400 }
              periodSeconds: 10
              failureThreshold: 30
            }
            {
              type: 'Liveness'
              httpGet: { path: '/api/ping', port: 8400 }
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: { path: '/api/ping', port: 8400 }
              periodSeconds: 10
            }
          ]
          volumeMounts: [
            {
              volumeName: 'static'
              mountPath: '/app/static'
            }
          ]
        }
      ]
      volumes: [
        {
          name: 'static'
          storageType: 'AzureFile'
          storageName: staticStorageName
          // The app runs as a non-root user; SMB mounts are owned by root by default.
          mountOptions: 'dir_mode=0777,file_mode=0777'
        }
      ]
      scale: {
        minReplicas: minReplicas
        // One replica: migrations run on startup, and a few tournaments a year need no more.
        maxReplicas: 1
      }
    }
  }
}

output id string = app.id
output fqdn string = app.properties.configuration.ingress.fqdn
