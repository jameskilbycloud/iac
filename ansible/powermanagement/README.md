# vSphere Power Management Ansible Playbooks

Automate ESXi host power management policies across your vSphere clusters using Ansible and Semaphore. Switch between **Low Power** and **Balanced** modes on all hosts in one or more clusters with a single task.

## Playbook Structure

| File | Purpose |
|------|---------|
| `run_set_power_low.yml` | Semaphore entry point - imports `set_power_policy.yml` with `power_policy=low-power` |
| `run_set_power_balanced.yml` | Semaphore entry point - imports `set_power_policy.yml` with `power_policy=balanced` |
| `set_power_policy.yml` | Core playbook - sets every connected host in the specified clusters to `power_policy` |
| `requirements.yml` | Pinned collection, only for running outside Semaphore |

## How It Works

The wrappers (`run_set_power_*.yml`) just `import_playbook` `set_power_policy.yml` with the policy set, so everything runs in one `ansible-playbook` process and each task shows in the Semaphore log.

The collection comes from Semaphore's bundled Ansible (13.5.0: ansible-core 2.20, `community.vmware` 6.2.0), so its version only changes when the Semaphore image is upgraded. That Ansible does **not** include `pyVmomi`, so the playbook pip-installs a pinned version (`pyvmomi_version`) into Ansible's own Python before setting the policy. It's a no-op once installed and reinstalls after an image upgrade. Without it, every run with a host powered on failed from 2026-12-05 to 12-18, and only runs with esx-a off passed, because there was nothing to change.

Until December 2026 the wrappers force-installed the latest `community.vmware` from Galaxy on every run (unpinned), patched its `requires_ansible` check, and ran the real playbook in a subprocess. A new collection release could break the 15:00/18:00 schedules untested, and failures were buried in one text block.

Outside Semaphore, install the pinned collection first: `ansible-galaxy collection install -r requirements.yml` (plus `pip install pyvmomi`).

## Hosts that are off, and vCenter outages

Hosts are looked up through the vCenter REST API and the policy is set host by host, only on hosts that are **connected and powered on**. Hosts that are off or disconnected (for example switched off to save power) are listed as skipped and do not fail the run. Before this, one powered-off host failed the whole run with `vmodl.fault.HostNotConnected`.

If vCenter answers `503` (booting or patching), the login is retried every 30 s for about 5 minutes before the run fails.

## Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `vcenter_host` | FQDN or IP of your vCenter Server | `vcsa.lab.local` |
| `vcenter_user` | vCenter user with host config privileges | `administrator@vsphere.local` |
| `vcenter_pass` | Password for the vCenter user (mark as secret) | |
| `cluster_names` | Cluster(s) to target - single string or list | `"GPU"` or `["GPU", "Compute"]` |

## Usage

### With Semaphore

1. Create a task template pointing at `run_set_power_low.yml` or `run_set_power_balanced.yml`
2. Add the variables above to a Variable Group (mark `vcenter_pass` as secret)
3. Run the task

### Command Line

Single cluster:
```bash
ansible-playbook run_set_power_low.yml \
  -e "vcenter_host=vcsa.local" \
  -e "vcenter_user=administrator@vsphere.local" \
  -e "vcenter_pass=YourPassword" \
  -e "cluster_names=GPU"
```

Multiple clusters:
```bash
ansible-playbook run_set_power_low.yml \
  -e '{"vcenter_host":"vcsa.local","vcenter_user":"administrator@vsphere.local","vcenter_pass":"YourPassword","cluster_names":["GPU","Compute"]}'
```

## Scheduling

For energy cost savings, schedule these playbooks in Semaphore:

- **Low Power** during expensive/low-demand periods (e.g. 16:00-19:00)
- **Balanced** outside those windows to restore full performance

## Prerequisites

- ansible-core 2.19+ (community.vmware 6.2.0 needs it; Semaphore has 2.20)
- Network connectivity from the Ansible runner to vCenter
- A vCenter user account with host power management permissions
- community.vmware 6.2.0: bundled with Semaphore; elsewhere see `requirements.yml`
- PyVmomi: installed by the playbook (pinned `pyvmomi_version`)
