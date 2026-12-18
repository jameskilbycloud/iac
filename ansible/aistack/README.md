# AI stack health check

`check_health.yml` is a read-only health check for the vGPU and the AI stack on
doc-1 (the stack itself is deployed from the private `docker` repo, `aistack/`).
It runs in Semaphore (IAC-Prod) every 15 minutes:

| Setting | Value |
|---|---|
| Template | `aistack_health_check` |
| Inventory | DockerGPUHosts (7), `ansible/semaphore_inventories/docker_gpu_hosts.yml` |
| Environment | AI Stack Health, secret `ha_token` (Home Assistant long-lived token) |
| Schedule | `*/15 * * * *` |

It checks the vGPU licence and CLS lease, `nvidia-smi` and ECC, GPU visibility in
the GPU containers, every aistack container, that loaded Ollama models are 100% on
the GPU, a real embedding probe every 8 h, and root disk usage. Problems push to
the Home Assistant phone notify service (only when the set of problems changes,
every 6 h while it persists, and on recovery) and turn the Semaphore task red.
State is in `/var/lib/aistack-health/` on the host.

Send a test push: run the template with extra vars `{"health_test_notification": true}`.
