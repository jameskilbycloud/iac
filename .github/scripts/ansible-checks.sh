#!/usr/bin/env bash
# Ansible checks for CI: ansible-lint (includes the playbook syntax check) and
# a parse check of the Semaphore inventories. Runs on the self-hosted runners
# without root or Docker: the tools go into a cached venv under ~/.cache.
#
# ANSIBLE_VERSION matches the Ansible bundled with Semaphore (13.5.0 =
# ansible-core 2.20, community.vmware 6.2.0), so CI checks against the same
# modules the templates run with. Bump it when the Semaphore image is upgraded.
set -euo pipefail

ANSIBLE_VERSION=13.5.0
ANSIBLE_LINT_VERSION=26.11.1

VENV="$HOME/.cache/ci-tools/ansible-$ANSIBLE_VERSION-lint-$ANSIBLE_LINT_VERSION"
if [ ! -x "$VENV/bin/ansible-lint" ]; then
  rm -rf "$VENV"
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install --quiet --disable-pip-version-check \
    "ansible==$ANSIBLE_VERSION" "ansible-lint==$ANSIBLE_LINT_VERSION"
fi
export PATH="$VENV/bin:$PATH"
export PYTHONWARNINGS=ignore
ansible --version | head -1
ansible-lint --version | head -1

status=0

echo "::group::Semaphore inventories parse"
for inv in ansible/semaphore_inventories/*.yml ansible/updates/inventory ansible/traefik/inventory; do
  # By default ansible-inventory only warns (exit 0) when a file does not
  # parse. Set per command: exported, it would also fail ansible-lint's
  # syntax check, which runs without an inventory.
  if out=$(ANSIBLE_INVENTORY_UNPARSED_FAILED=true ansible-inventory -i "$inv" --list 2>&1 >/dev/null); then
    echo "ok   $inv"
  else
    echo "::error file=$inv::inventory does not parse"
    echo "$out"
    status=1
  fi
done
echo "::endgroup::"

echo "::group::ansible-lint"
# Inside GitHub Actions, ansible-lint also adds annotations to the PR diff.
ansible-lint ansible || status=1
echo "::endgroup::"

exit "$status"
