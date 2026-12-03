import fs from 'fs';
import path from 'path';

export type ProjectType = 'node' | 'python' | 'rust' | 'go' | 'java' | 'csharp' | 'generic';

export function detectProjectType(dirPath: string): ProjectType {
  const files = fs.readdirSync(dirPath);
  const fileNames = files.map(f => f.toLowerCase());

  if (fileNames.includes('package.json') || fileNames.includes('yarn.lock') || fileNames.includes('pnpm-lock.yaml')) {
    return 'node';
  }
  if (fileNames.includes('requirements.txt') || fileNames.includes('setup.py') || fileNames.includes('pyproject.toml')) {
    return 'python';
  }
  if (fileNames.includes('cargo.toml')) {
    return 'rust';
  }
  if (fileNames.includes('go.mod')) {
    return 'go';
  }
  if (fileNames.includes('pom.xml') || fileNames.includes('build.gradle')) {
    return 'java';
  }
  if (fileNames.includes('*.csproj') || fileNames.includes('*.sln')) {
    return 'csharp';
  }

  return 'generic';
}

const gitignoreTemplates: Record<ProjectType, string> = {
  node: `# Dependencies
node_modules/
npm-debug.log*
yarn-debug.log*
yarn-error.log*
pnpm-debug.log*

# Environment variables
.env
.env.local
.env.*.local

# Build output
dist/
build/
.next/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store

# Logs
logs/
*.log
`,

  python: `# Virtual environment
venv/
env/
ENV/
.venv/

# Python cache
__pycache__/
*.py[cod]
*$py.class
*.so
.Python

# Distribution / packaging
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg

# Environment
.env
.env.local

# IDE
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store

# Testing
.pytest_cache/
.coverage
htmlcov/

# Jupyter
.ipynb_checkpoints/
`,

  rust: `# Build
/target/
Cargo.lock

# IDE
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store

# Environment
.env
.env.local
`,

  go: `# Binaries
*.exe
*.exe~
*.dll
*.so
*.dylib

# Test binaries
*.test

# Output of code coverage
*.out

# IDE
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store

# Environment
.env
.env.local
`,

  java: `# Compiled class files
*.class

# Log files
*.log

# BlueJ files
*.ctxt

# Mobile Tools for Java (J2ME)
.mtj.tmp/

# Gradle
.gradle/
build/

# Maven
target/
pom.xml.tag
pom.xml.releaseBackup

# IDE
.vscode/
.idea/
*.iml
*.swp
*.swo
*~
.DS_Store

# Environment
.env
.env.local
`,

  csharp: `# Build results
[Dd]ebug/
[Dd]ebugPublic/
[Rr]elease/
[Rr]eleases/
x64/
x86/
[Ww][Ii][Nn]32/

# Visual Studio
.vs/
*.sln.docstates

# IDE
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store

# NuGet
*.nupkg
*.snupkg

# Environment
.env
.env.local
`,

  generic: `# Build artifacts
build/
dist/
*.o
*.a
*.lib

# IDE
.vscode/
.idea/
*.swp
*.swo
*~
.DS_Store

# OS
.DS_Store
Thumbs.db

# Environment
.env
.env.local

# Logs
*.log
logs/
`,
};

export function generateGitignore(projectType: ProjectType): string {
  return gitignoreTemplates[projectType];
}

export function ensureGitignore(dirPath: string): string | null {
  const gitignorePath = path.join(dirPath, '.gitignore');

  if (fs.existsSync(gitignorePath)) {
    return null;
  }

  const projectType = detectProjectType(dirPath);
  const content = generateGitignore(projectType);
  fs.writeFileSync(gitignorePath, content, 'utf-8');

  return projectType;
}
