# Using Two GitHub Accounts on One Mac

This covers setting up separate SSH keys for a personal and work GitHub account so
both work simultaneously — no logging in and out.

---

## One-time Setup

### 1. Generate SSH keys

Run each command and press Enter through all prompts (no passphrase required).

```bash
ssh-keygen -t ed25519 -C "your-personal@email.com" -f ~/.ssh/github_personal
ssh-keygen -t ed25519 -C "your-work@email.com"     -f ~/.ssh/github_work
```

### 2. Add keys to the SSH agent

```bash
ssh-add ~/.ssh/github_personal
ssh-add ~/.ssh/github_work
```

To make this survive reboots, add both lines to your `~/.zprofile`:

```bash
echo 'ssh-add --apple-use-keychain ~/.ssh/github_personal 2>/dev/null' >> ~/.zprofile
echo 'ssh-add --apple-use-keychain ~/.ssh/github_work 2>/dev/null'     >> ~/.zprofile
```

### 3. Add each public key to the right GitHub account

Copy the personal key and paste it into your personal GitHub:

```bash
cat ~/.ssh/github_personal.pub | pbcopy
```

Go to: github.com → Settings → SSH and GPG keys → New SSH key → paste → save.

Then do the same for your work account:

```bash
cat ~/.ssh/github_work.pub | pbcopy
```

Log into your work GitHub account and repeat.

### 4. SSH config (already created at ~/.ssh/config)

The config file at `~/.ssh/config` is already set up with these two host aliases:

```
Host github-personal   →  uses ~/.ssh/github_personal
Host github-work       →  uses ~/.ssh/github_work
```

### 5. Test both connections

```bash
ssh -T git@github-personal   # Hi <personal-username>! You've successfully authenticated...
ssh -T git@github-work       # Hi <work-username>!   You've successfully authenticated...
```

---

## Per-repo: Setting the Right Remote

The host alias in the remote URL is what controls which account is used.
No switching needed — each repo just points to the right alias.

### For a personal repo

```bash
git remote set-url origin git@github-personal:YOUR_PERSONAL_USERNAME/repo-name.git
```

### For a work repo

```bash
git remote set-url origin git@github-work:YOUR_WORK_USERNAME/repo-name.git
```

### This project (housebot)

Since housebot lives under your personal account:

```bash
cd "/Users/tedros.mccoy/Cursor Projects/housebot"
git remote set-url origin git@github-personal:YOUR_PERSONAL_USERNAME/housebot.git
```

Replace `YOUR_PERSONAL_USERNAME` with your actual personal GitHub username.

Check the current remote at any time:

```bash
git remote -v
```

---

## Cloning New Repos

Instead of using `git@github.com:...` (which picks the default key), use the alias:

```bash
# Personal repo
git clone git@github-personal:username/repo.git

# Work repo
git clone git@github-work:username/repo.git
```

---

## Setting Per-repo Git Identity (name + email)

GitHub uses the commit email to attribute commits to the right account.
Set it per repo so work commits don't show your personal email:

```bash
# Inside a work repo
git config user.name  "Your Name"
git config user.email "your-work@email.com"

# Inside a personal repo
git config user.name  "Your Name"
git config user.email "your-personal@email.com"
```

Or set a global default and only override in work repos:

```bash
git config --global user.email "your-personal@email.com"
```

---

## Quick Reference

| Task | Command |
|---|---|
| Check which key a host uses | `ssh -T git@github-personal` |
| See repo remote | `git remote -v` |
| Switch remote to personal | `git remote set-url origin git@github-personal:USER/repo.git` |
| Switch remote to work | `git remote set-url origin git@github-work:USER/repo.git` |
| List loaded SSH keys | `ssh-add -l` |
| Re-add keys after reboot | `ssh-add ~/.ssh/github_personal && ssh-add ~/.ssh/github_work` |
