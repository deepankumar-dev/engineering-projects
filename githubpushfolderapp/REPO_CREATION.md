# Direct Repository Creation

The CLI can **create GitHub repositories automatically** without you ever visiting GitHub's website.

## How It Works

### Method 1: Interactive (Recommended)

```bash
github-push push /path/to/project
```

When no remote exists, it asks:
```
? Create a new GitHub repository? (Y/n)
```

If you select "Yes", it prompts for:
- **Repository name** (auto-filled with folder name)
- **Description** (optional)
- **Private/Public** (default: public)

Then it automatically:
1. Creates the repo on GitHub
2. Adds it as the `origin` remote
3. Commits your code
4. Pushes everything

### Method 2: Direct Creation Flag

```bash
github-push push /path/to/project --create
```

This automatically creates the repo with:
- Name from your folder
- Public access
- No description

### Method 3: With Custom Repo Name (Enhanced)

Create an enhanced version with:

```bash
github-push push /path/to/project --create --repo-name my-awesome-project
```

## Authentication Required

To create repos, you need a GitHub Personal Access Token with `repo` scope:

### Setup Token

1. Go to GitHub → Settings → Developer settings → Personal access tokens
2. Click "Generate new token"
3. Select scope: `repo` (full control of private/public repos)
4. Copy the token

4. Save it:
```bash
github-push config token --set ghp_xxxxxxxxxxxxx
```

Or just run the command - it will prompt you if needed:
```bash
github-push push /path/to/my-project --create
# → Prompts for token if not saved
# → Creates repo
# → Pushes code
```

## What Gets Created on GitHub

The created repository includes:
- ✅ Same name as your local folder (customizable)
- ✅ Auto-initialized (empty commit)
- ✅ Ready to receive your push
- ✅ Private or Public (your choice)

## Behind the Scenes

The flow is:

```
User runs: github-push push /path/to/project --create
    ↓
Check if git repo exists → Initialize if needed
    ↓
Check if remote "origin" exists → NO
    ↓
Prompt "Create new repo?" → YES
    ↓
Prompt for GitHub token (if not saved)
    ↓
Validate token with GitHub API
    ↓
Create repo via GitHub API (octokit)
    ↓
Add repo URL as "origin" remote
    ↓
Stage all files
    ↓
Commit with message
    ↓
Push to GitHub (with -u flag for new branch)
    ↓
Display success with repo URL
```

## Example Walkthrough

```bash
$ github-push push ~/my-project --create

🚀 GitHub Push CLI

Project path: /Users/you/my-project

✓ Git repository found
✓ .gitignore created (node)
Checking remote repository...
? Create a new GitHub repository? › (Y/n)
```

Select "Yes":

```
? Repository name: › my-project
? Description (optional): › My awesome project
? Make it private? › (y/N)

Creating repository on GitHub...
✓ Repository created: https://github.com/you/my-project
Configuring git user...
✓ Git user configured
Staging changes...
✓ Changes staged
? Commit message: › (Update 2026-08-29)
```

Then it automatically:

```
Committing with message "Update 2026-08-29"...
✓ Changes committed (a1b2c3d)
Pushing to GitHub...
✓ Changes pushed

✓ Successfully pushed to GitHub!

Summary:
  Commit: a1b2c3d
  Message: Update 2026-08-29
  Repository: https://github.com/you/my-project

View your repository: https://github.com/you/my-project
```

## Token Scope Required

Make sure your Personal Access Token has:

```
✅ repo (Full control of private repositories)
  - repo:status
  - repo_deployment
  - public_repo
  - repo:invite
```

## Security Notes

- Tokens are stored in **OS keychain** (macOS/Windows/Linux)
- Falls back to `.env` in `~/.github-push-cli/` if keychain unavailable
- Never logged or displayed in output
- Safely masked when shown: `ghp_xxxxxxxxxxxx1234`

## CI/CD Integration

For automated deployments:

```bash
export GITHUB_TOKEN=ghp_xxxxxxxxxxxxx
github-push push /path/to/project \
  --create \
  -m "Automated deployment" \
  --skip-prompts
```

The CLI will:
- Use the token from env var
- Create repo without interactive prompts
- Commit and push automatically

## Troubleshooting

**"Invalid GitHub token"**
```bash
github-push config token --delete
github-push config token --set <new-token>
```

**"Repository already exists"**
The repo was already created. Either:
- Use a different project folder name
- Delete the repo on GitHub and try again
- Specify repo URL manually: `-u https://github.com/user/existing-repo`

**"Permission denied"**
Your token might not have `repo` scope. Create a new one with proper permissions.
