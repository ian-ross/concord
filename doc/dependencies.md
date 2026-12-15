packages/api
  packages/base

packages/base
  packages/services

packages/services
  <none>

packages/storage-api
  packages/storage-common
  packages/api
  packages/base

packages/storage-common
  packages/base

packages/storage-local
  packages/storage-common
  packages/base

packages/toolkit
  packages/storage-api
  packages/api
  packages/base

packages/workflows
  packages/base


apps/api
  packages/api
  packages/workflows
  packages/storage-local
  packages/base

apps/cli
  packages/api
  packages/workflows
  packages/storage-local
  packages/base

apps/dev-cli
  packages/api
  packages/workflows
  packages/storage-local
  packages/base

apps/worker
  packages/workflows
  packages/api
  packages/base

