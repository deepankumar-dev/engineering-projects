# GitHub Push CLI

A powerful Node.js CLI tool that automates pushing a local project folder to GitHub with intelligent git initialization, authentication, and repository management.

## Features

- ✅ **Git Initialization**: Automatically initializes git if not already a repository
- ✅ **Smart .gitignore**: Detects project type (Node, Python, Rust, Go, Java, etc.) and creates appropriate .gitignore
- ✅ **Remote Management**: Handles adding GitHub remotes with flexible options
- ✅ **GitHub API Integration**: Create repositories directly via GitHub API with your token
- ✅ **Secure Token Storage**: Stores GitHub tokens securely using OS keychain (with .env fallback)
- ✅ **Intelligent Commit Messages**: Generate or accept custom commit messages
- ✅ **Branch Detection**: Automatically detects and pushes to the correct branch (main/master)
- ✅ **Error Handling**: Graceful error handling with helpful messages for common issues
- ✅ **Interactive Prompts**: User-friendly prompts for all required inputs
- ✅ **Batch Operations**: Stage, commit, and push in one command

## Installation

### From Source

```bash
git clone https://github.com/yourusername/github-push-cli.git
cd github-push-cli
npm install
npm run build
npm install -g .
```

### Using npm

```bash
npm install -g github-push-cli
```

## Quick Start

### 1. Set Up Authentication

**Option A: Using GitHub CLI (Recommended)**
```bash
gh auth login
```

**Option B: Using Personal Access Token**
```bash
github-push config token --set ghp_xxxxxxxxxxxxx
```

### 2. Push a Project

```bash
# Using current directory
github-push push

# Specify project path
github-push push /path/to/project

# With custom commit message
github-push push /path/to/project -m "Initial commit"

# Create a new GitHub repository
github-push push /path/to/project --create

# Specify existing GitHub repo URL
github-push push /path/to/project -u https://github.com/user/repo
```

## Usage

### Basic Commands

```bash
# Push project with interactive prompts
github-push push

# Push with all options specified (no prompts)
github-push push /path/to/project \
  -u https://github.com/user/repo.git \
  -m "Initial commit" \
  --skip-prompts

# Push to a specific branch
github-push push /path/to/project -b develop
```

### Configuration Commands

```bash
# Check if token is configured
github-push config token

# Set GitHub token
github-push config token --set ghp_xxxxxxxxxxxxx

# Delete stored token
github-push config token --delete

# Show masked token (last 4 chars visible)
github-push config token --show
```

### Help

```bash
# Show general help
github-push --help

# Show setup instructions
github-push help-setup

# Show push command help
github-push push --help
```

## Options

### push Command

| Option | Short | Type | Description |
|--------|-------|------|-------------|
| `--url` | `-u` | string | GitHub repository URL |
| `--message` | `-m` | string | Commit message |
| `--branch` | `-b` | string | Branch name (default: main) |
| `--create` | | flag | Create new GitHub repository |
| `--skip-prompts` | | flag | Skip all interactive prompts |

## Authentication

### GitHub Personal Access Token

1. Go to GitHub Settings → Developer settings → Personal access tokens
2. Click "Generate new token"
3. Select scopes: `repo` (full control of private repositories)
4. Generate and copy the token
5. Store it:
   ```bash
   github-push config token --set ghp_xxxxxxxxxxxxx
   ```

### GitHub CLI

If you have `gh` installed and authenticated:
```bash
gh auth login
```

The tool will automatically use your GitHub CLI authentication.

## Project Type Detection

The tool automatically detects your project type and generates an appropriate .gitignore:

- **Node.js**: package.json, yarn.lock, pnpm-lock.yaml
- **Python**: requirements.txt, setup.py, pyproject.toml
- **Rust**: Cargo.toml
- **Go**: go.mod
- **Java**: pom.xml, build.gradle
- **C#**: .csproj, .sln
- **Generic**: Default template for unknown projects

## Error Handling

The tool provides clear error messages for common issues:

| Error | Cause | Solution |
|-------|-------|----------|
| `AUTH_FAILED` | Invalid or expired token | Re-authenticate with `gh auth login` or update token |
| `NO_INTERNET` | No internet connection | Check your internet connection |
| `MERGE_CONFLICT` | Remote branch conflicts with local | Pull and resolve conflicts manually |
| `NON_FAST_FORWARD` | Remote has diverged from local | Pull latest changes first |
| `NOTHING_TO_COMMIT` | No changes detected | Make sure you've made changes to files |
| `INVALID_REPO_URL` | Malformed GitHub URL | Ensure URL is in format: https://github.com/user/repo |

## Configuration Files

### Default Config Location

- **Linux/Mac**: `~/.github-push-cli/.env`
- **Windows**: `%USERPROFILE%\.github-push-cli\.env`

### Environment Variables

```env
# GitHub Personal Access Token
GITHUB_TOKEN=ghp_xxxxxxxxxxxxx

# GitHub username (optional)
GITHUB_USERNAME=your_username

# Disable keychain storage (useful for CI/CD)
DISABLE_KEYCHAIN=false
```

## Security

- ✅ Tokens are stored in OS keychain when available (macOS/Windows)
- ✅ Falls back to encrypted .env file in user home directory
- ✅ Never logs sensitive information
- ✅ Tokens are masked in output

## Development

### Build

```bash
npm run build
```

### Run Development

```bash
npm run dev
```

### Testing

```bash
# Run tests
npm test

# Watch mode
npm run test:watch

# Coverage report
npm run test:coverage
```

### Type Checking

```bash
npm run lint
```

## Project Structure

```
.
├── src/
│   ├── cli.ts                 # CLI entry point
│   ├── core/
│   │   ├── gitManager.ts      # Git operations wrapper
│   │   ├── configManager.ts   # Secure config storage
│   │   └── githubManager.ts   # GitHub API integration
│   ├── utils/
│   │   ├── gitignore.ts       # .gitignore generation
│   │   ├── errorHandler.ts    # Error handling
│   │   └── validators.ts      # Input validation
│   └── workflows/
│       └── pushWorkflow.ts    # Main automation flow
├── tests/
│   ├── utils.test.ts          # Utility tests
│   └── gitManager.test.ts     # Git manager tests
├── package.json
├── tsconfig.json
└── README.md
```

## Examples

### Example 1: Simple Push

```bash
github-push push ~/my-project
```

### Example 2: Create and Push New Project

```bash
github-push push ~/new-project --create --message "Initial commit"
```

### Example 3: Push with Existing Repository

```bash
github-push push ~/existing-project -u https://github.com/myuser/myrepo.git
```

### Example 4: Automated CI/CD

```bash
github-push push /app \
  -u https://github.com/org/repo.git \
  -m "CI/CD deployment" \
  --skip-prompts
```

## Troubleshooting

### "Authentication failed" Error

1. Verify your token is valid: `github-push config token --show`
2. Re-authenticate with GitHub CLI: `gh auth login`
3. Delete and reset token: `github-push config token --delete` and `github-push config token --set <new-token>`

### "Repository already exists" Error

The remote already exists. Use a different repository URL or add it manually:
```bash
git remote set-url origin https://github.com/user/repo.git
```

### "Nothing to commit" Error

Ensure you have made changes to files in your project directory.

### Token Not Saved

If keychain is not available, tokens are saved in `~/.github-push-cli/.env`. Make sure this directory has proper permissions.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## License

MIT © S. Deepan Kumar

## Support

For issues, questions, or suggestions, please open an issue on GitHub.

---

**Made with ❤️ to make GitHub workflow easier**
