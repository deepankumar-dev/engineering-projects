# GitHub Push CLI - Quick Start

## Installation

```bash
npm install -g .
# or
npm run build
node dist/cli.js push --help
```

## Authentication Setup

### Option 1: GitHub CLI (Recommended)
```bash
gh auth login
```

### Option 2: Personal Access Token
```bash
github-push config token --set ghp_xxxxxxxxxxxxx
```

## Basic Usage

### Push current directory to GitHub
```bash
github-push push
```

### Push with specific path
```bash
github-push push /path/to/project
```

### Create new repo and push
```bash
github-push push /path/to/project --create
```

### Push with custom commit message
```bash
github-push push /path/to/project -m "Initial commit"
```

### Specify existing GitHub repo
```bash
github-push push /path/to/project -u https://github.com/user/repo.git
```

### Non-interactive mode (CI/CD)
```bash
github-push push /path/to/project \
  -u https://github.com/user/repo.git \
  -m "Automated push" \
  --skip-prompts
```

## Commands

| Command | Purpose |
|---------|---------|
| `push [path]` | Push project to GitHub |
| `config token` | Manage GitHub token |
| `help-setup` | Show setup instructions |

## Development

```bash
# Build
npm run build

# Test
npm test

# Watch tests
npm run test:watch

# Type check
npm run lint

# Development mode
npm run dev
```

## Troubleshooting

**"Authentication failed"**
- Re-run `gh auth login`
- Or update token: `github-push config token --set <new-token>`

**"Nothing to commit"**
- Make changes to your project files first

**"Repository already exists"**
- Use a different repository URL
- Or remove the remote: `git remote remove origin`

## Features

✅ Auto-initialize git repos
✅ Smart .gitignore generation  
✅ GitHub authentication (gh or token)
✅ Create repos via GitHub API
✅ Secure token storage
✅ Handles merge conflicts & auth errors
✅ Interactive prompts with defaults
✅ Cross-platform (Windows, Mac, Linux)

## Support

See full documentation in README.md
