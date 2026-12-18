# Semaphore inventories

These are the inventories for the Semaphore project **IAC-Prod**. They live in the repo so that changes are reviewed and checked by CI, instead of being typed into the Semaphore UI. Each one is set up in Semaphore as a *File* inventory that points at its path in the `iac` repository.

| File | Semaphore inventory | Templates |
|------|---------------------|-----------|
| `docker_hosts.yml` | DockerHosts (8) | install_docker, install portainer agent |
| `docker_gpu_hosts.yml` | DockerGPUHosts (7) | install_nvidia_guest_drivers, install_nvidia_container_toolkit, aistack_health_check |
| `vcenter.yml` | Prod vCentre (12) | vSpherePowerLow, vSpherePowerBalanced |
| `mikrotik.yml` | MikrotikAdmin (13) | MikrotikUpdateInterface, SwOS port map (template to create) |
| `vcf_offline_bundle.yml` | VCF Offline Bundle (14) | vcf offline bundle server |

Two other Semaphore inventories already live next to their playbooks:
- `ansible/updates/inventory` (UbuntuAutoPatch, 9)
- `ansible/traefik/inventory` (Traefik Hosts, 11)

The SSH key and become password are set on each inventory in Semaphore. Don't put `ansible_user`, `ansible_ssh_private_key_file` or become settings in these files. Inventory variables override the values Semaphore passes on the command line.

Semaphore pulls `main` before every task, so a merged change applies from the next run. CI checks that every inventory here parses.
