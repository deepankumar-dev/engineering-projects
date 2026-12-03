# Usage Examples - Direct Repository Creation

## Quick Examples

### Create repo with default settings (Interactive)
```bash
github-push push ~/my-project --create
```
Shows prompts for:
- Repository name
- Description
- Private/Public

### Create repo with custom name (No prompts)
```bash
github-push push ~/my-project \
  --create \
  --repo-name my-awesome-app \
  --skip-prompts
```

### Create private repository
```bash
github-push push ~/my-project \
  --create \
  --private \
  --skip-prompts
```

### Create with custom message
```bash
github-push push ~/my-project \
  --create \
  -m "Initial project setup" \
  --skip-prompts
```

### Full automation (CI/CD)
```bash
export GITHUB_TOKEN=ghp_xxxxxxxxxxxxx

github-push push /app \
  --create \
  --repo-name my-ci-app \
  --private \
  -m "Automated CI deployment" \
  --skip-prompts
```

---

## Common Workflows

### 1️⃣ New Project from Scratch

```bash
# Initialize local project
mkdir my-project
cd my-project
npm init -y

# Add some files
echo "console.log('Hello')" > index.js

# Push to GitHub (creates repo automatically)
github-push push . --create

# Output:
# ✓ Git repository initialized
# ✓ .gitignore created (node)
# ✓ Repository created: https://github.com/user/my-project
# ✓ Changes committed (a1b2c3d)
# ✓ Changes pushed
```

### 2️⃣ Existing Project to GitHub

```bash
# Your project already has files
cd ~/existing-project

# Create repo and push everything
github-push push . --create --repo-name existing-project

# Done! All files are now on GitHub
```

### 3️⃣ Private Repository (Team Project)

```bash
github-push push ~/team-project \
  --create \
  --private \
  -m "Team collaboration project"
```

### 4️⃣ Rename While Pushing

```bash
# Local folder: "my-app"
# GitHub repo: "awesome-app"
github-push push ~/my-app \
  --create \
  --repo-name awesome-app \
  -m "Initial commit"
```

### 5️⃣ Docker/Container Workflow

```bash
# Inside your container
github-push push /app \
  --create \
  --repo-name myapp-prod \
  --private \
  -m "Production deployment $(date)" \
  --skip-prompts
```

### 6️⃣ Batch Upload Multiple Projects

```bash
#!/bin/bash
for project in ~/projects/*/; do
  github-push push "$project" \
    --create \
    --skip-prompts
done
```

---

## Advanced Scenarios

### Scenario 1: Create with Description

```bash
# This will prompt for description during creation
github-push push ~/my-project --create

# Interactive prompts:
# ? Repository name: › my-project
# ? Description (optional): › This is my awesome project
# ? Make it private? › (y/N)
```

### Scenario 2: Overwrite with Different Token

```bash
# Save new token
github-push config token --set ghp_new_token_here

# Then create and push
github-push push ~/my-project --create
```

### Scenario 3: Create Multiple Repos from Same Base

```bash
# Clone a base project multiple times
for name in backend frontend mobile; do
  cp -r base-project $name
  cd $name
  github-push push . \
    --create \
    --repo-name myorg-$name \
    --private \
    -m "Initial $name setup" \
    --skip-prompts
  cd ..
done
```

---

## What Happens Behind the Scenes

When you run:
```bash
github-push push ~/my-project --create --repo-name my-app --skip-prompts
```

The CLI automatically:

1. ✅ **Initialize Git** (if needed)
   ```bash
   git init
   ```

2. ✅ **Create .gitignore** (based on project type)
   ```bash
   # Detects Node.js, Python, etc.
   # Generates appropriate .gitignore
   ```

3. ✅ **Create GitHub Repository** (via API)
   ```bash
   # Uses your token to create repo on GitHub
   # Returns: https://github.com/user/my-app
   ```

4. ✅ **Add Remote**
   ```bash
   git remote add origin https://github.com/user/my-app.git
   ```

5. ✅ **Stage Files**
   ```bash
   git add .
   ```

6. ✅ **Create Commit**
   ```bash
   git commit -m "Initial project setup"
   ```

7. ✅ **Push to GitHub**
   ```bash
   git push -u origin main
   ```

8. ✅ **Show Result**
   ```
   ✓ Successfully pushed to GitHub!
   View your repository: https://github.com/user/my-app
   ```

---

## Flags Reference

| Flag | Type | Purpose |
|------|------|---------|
| `--create` | boolean | Create new GitHub repo |
| `--repo-name <name>` | string | Custom repo name |
| `--private` | boolean | Make repo private |
| `-m, --message <msg>` | string | Commit message |
| `-u, --url <url>` | string | Existing repo URL |
| `-b, --branch <branch>` | string | Target branch |
| `--skip-prompts` | boolean | No interactive prompts |

---

## Error Handling

### "Repository already exists"
```bash
# The repo name was already taken
# Solution: Use a different name
github-push push ~/my-project \
  --create \
  --repo-name my-unique-project-name
```

### "Invalid GitHub token"
```bash
# The token is expired or invalid
# Solution: Create a new token and save it
github-push config token --set ghp_new_token_here
github-push push ~/my-project --create
```

### "Authentication failed"
```bash
# Token doesn't have 'repo' scope
# Solution: Create a new token with 'repo' scope
# Go to: GitHub → Settings → Developer settings → Personal tokens
```

---

## Integration Examples

### GitHub Actions (Auto-push on commit)
```yaml
name: Push to Main Repo
on: [push]
jobs:
  push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-node@v2
        with:
          node-version: '18'
      - run: npm install -g github-push-cli
      - run: |
          export GITHUB_TOKEN=${{ secrets.GITHUB_TOKEN }}
          github-push push . \
            -u https://github.com/${{ github.repository }} \
            -m "Auto-push from Actions" \
            --skip-prompts
```

### GitLab CI/CD
```yaml
push_to_github:
  stage: deploy
  script:
    - npm install -g github-push-cli
    - export GITHUB_TOKEN=$GITHUB_TOKEN
    - github-push push . --create --skip-prompts
  only:
    - main
```

### Pre-commit Hook
```bash
#!/bin/bash
# .git/hooks/pre-commit
if [ -f ".auto-push" ]; then
  github-push push . --skip-prompts
fi
```

---

## Time Savings

| Workflow | Traditional | With CLI |
|----------|-------------|----------|
| New project to GitHub | 5-10 min | 10 seconds |
| Batch upload 10 projects | 50-100 min | 1-2 min |
| CI/CD deployment | 10 min setup | 1 command |
| Team onboarding | Manual for each | Automated |

---

## Pro Tips

✨ **Save your token securely** - then you never have to enter it again:
```bash
github-push config token --set ghp_xxxxxxxxxxxxx
```

✨ **Use in scripts** - combine with `--skip-prompts`:
```bash
github-push push /path --create --repo-name $PROJECT_NAME --skip-prompts
```

✨ **Check token status** - without seeing it:
```bash
github-push config token --show
# Output: ghp_xxxxxxxxxxxx1234 (masked)
```

✨ **Deploy from anywhere** - works in Docker, CI/CD, remote servers:
```bash
docker run -e GITHUB_TOKEN=ghp_xxx my-app github-push push /src --create --skip-prompts
```
