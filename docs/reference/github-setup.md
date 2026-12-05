Here are the steps, in order. Everything was done on `pdp-ubuntu-poc` (10.244.238.99), which turned out to be the same machine Devin runs on.

### Part 1: Passwordless SSH to 10.244.238.99
1. **Checked the existing setup.** `~/.ssh` had `id_rsa` and `aias_ed25519` but no `config` file. Port 22 was open and the server accepted key and password logins. This check also saved the host's key in `~/.ssh/known_hosts`.
2. **Created a login key** with no passphrase:
   `ssh-keygen -t ed25519 -f ~/.ssh/archguard_ed25519 -N ""`
3. **Created `~/.ssh/config`** (permissions 600) with an `archguard-remote` entry: host 10.244.238.99, user `root`, that key.
4. **You ran** `ssh-copy-id -i ~/.ssh/archguard_ed25519.pub root@10.244.238.99` and typed the password once.
5. **Checked the login:** `ssh -o BatchMode=yes archguard-remote 'hostname && whoami'` printed `pdp-ubuntu-poc` / `root` with no password prompt.
6. **Found that 10.244.238.99 is this machine.** The IP is on `ens192` and `/etc/machine-id` is the same on both ends, so Part 1 only lets the machine log in to itself. It's harmless but not needed for this project.

### Part 2: GitHub access for ArchGuard-AI
7. **Looked at the project folder.** `/root/projects/ArchGuard-AI` was empty and not yet a git repo. There was no global git config.
8. **Created a GitHub key** with no passphrase:
   `ssh-keygen -t ed25519 -f ~/.ssh/github_ed25519 -N "" -C "pradeep.barc.ai@gmail.com"`
9. **Added a `github.com` entry to `~/.ssh/config`** so every GitHub connection uses that key (`User git`, `IdentitiesOnly yes`).
10. **Saved GitHub's host key** with `ssh-keyscan`. Its fingerprint, `SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU`, matches the one GitHub publishes.
11. **Set up the repo:**
    ```
    git init -b main
    git remote add origin git@github.com:pradeepbarcai-beep/ArchGuard-AI.git
    git config user.email "pradeep.barc.ai@gmail.com"
    git config user.name  "Pradeep"
    ```
    The name and email are set for this repo only.
12. **You added the public key** to GitHub → Settings → SSH and GPG keys on the `pradeepbarcai-beep` account.
13. **Checked the GitHub login:** `ssh -T git@github.com` replied "Hi pradeepbarcai-beep! You've successfully authenticated".
14. **Pulled the code:** `git fetch origin`, then `git checkout -b main --track origin/main`. This brought down `README.md` from commit `6eddbb9 Initial commit`.
15. **Checked pushing:** `git push --dry-run` returned "Everything up-to-date", so write access works.

### Files that were created or changed
- `~/.ssh/archguard_ed25519` and `.pub`: the machine-login key from Part 1.
- `~/.ssh/github_ed25519` and `.pub`: the GitHub key. It works for every repo on your account.
- `~/.ssh/config`: the `archguard-remote` and `github.com` entries.
- `~/.ssh/known_hosts`: now includes this host's key and GitHub's key.
- `/root/.ssh/authorized_keys`: now includes `archguard_ed25519.pub`, added by `ssh-copy-id`.
- `/root/projects/ArchGuard-AI/.git`: the repo, with `origin` and the commit name/email.