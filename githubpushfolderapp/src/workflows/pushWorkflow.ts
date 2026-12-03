import chalk from 'chalk';
import ora from 'ora';
import inquirer from 'inquirer';
import { GitManager } from '../core/gitManager';
import { GitHubManager } from '../core/githubManager';
import { ConfigManager } from '../core/configManager';
import { ensureGitignore } from '../utils/gitignore';
import { normalizeRepoUrl, validateCommitMessage, validateRepoUrl } from '../utils/validators';
import { GitPushError } from '../utils/errorHandler';

export interface PushWorkflowOptions {
  projectPath: string;
  repoUrl?: string;
  commitMessage?: string;
  branch?: string;
  createRepo?: boolean;
  repoName?: string;
  isPrivate?: boolean;
  skipPrompts?: boolean;
}

export class PushWorkflow {
  private git: GitManager;
  private github: GitHubManager;
  private config: ConfigManager;
  private options: PushWorkflowOptions;

  constructor(options: PushWorkflowOptions) {
    this.options = options;
    this.git = new GitManager(options.projectPath);
    this.github = new GitHubManager();
    this.config = new ConfigManager();
  }

  async execute(): Promise<{ success: boolean; commitHash?: string; repoUrl?: string }> {
    const spinner = ora();

    try {
      spinner.start('Initializing...');

      // Step 1: Ensure git repository
      await this.ensureGitRepo(spinner);

      // Step 2: Ensure .gitignore
      await this.ensureGitignore(spinner);

      // Step 3: Setup remote
      await this.setupRemote(spinner);

      // Step 4: Configure git user
      await this.configureGitUser(spinner);

      // Step 5: Stage changes
      await this.stageChanges(spinner);

      // Step 6: Get commit message
      const commitMessage = await this.getCommitMessage();

      // Step 7: Commit
      const commitInfo = await this.commitChanges(spinner, commitMessage);

      // Step 8: Push
      const remoteUrl = await this.git.getRemoteUrl('origin');
      await this.pushChanges(spinner);

      spinner.succeed(chalk.green('✓ Successfully pushed to GitHub!'));
      console.log();
      console.log(chalk.cyan('Summary:'));
      console.log(chalk.gray(`  Commit: ${commitInfo?.hash.slice(0, 7)}`));
      console.log(chalk.gray(`  Message: ${commitMessage}`));
      console.log(chalk.gray(`  Repository: ${remoteUrl}`));
      console.log();
      console.log(chalk.green(`View your repository: ${remoteUrl}`));

      return {
        success: true,
        commitHash: commitInfo?.hash,
        repoUrl: remoteUrl || undefined,
      };
    } catch (error) {
      spinner.fail();
      throw error;
    }
  }

  private async ensureGitRepo(spinner: any): Promise<void> {
    const isRepo = await this.git.isRepository();

    if (!isRepo) {
      spinner.text = 'Initializing git repository...';
      await this.git.initRepository();
      spinner.succeed(chalk.green('✓ Git repository initialized'));
    } else {
      spinner.succeed(chalk.green('✓ Git repository found'));
    }
  }

  private async ensureGitignore(spinner: any): Promise<void> {
    spinner.text = 'Ensuring .gitignore...';
    const projectType = ensureGitignore(this.options.projectPath);

    if (projectType) {
      spinner.succeed(chalk.green(`✓ .gitignore created (${projectType})`));
    } else {
      spinner.succeed(chalk.green('✓ .gitignore already exists'));
    }
  }

  private async setupRemote(spinner: any): Promise<void> {
    spinner.text = 'Checking remote repository...';

    const hasOrigin = await this.git.hasRemote('origin');

    if (hasOrigin) {
      const url = await this.git.getRemoteUrl('origin');
      spinner.succeed(chalk.green(`✓ Remote found: ${url}`));
      return;
    }

    let repoUrl = this.options.repoUrl;

    if (!repoUrl) {
      if (this.options.skipPrompts) {
        throw new GitPushError('NO_REMOTE', 'No remote URL provided');
      }

      spinner.stop();

      const createNew = await inquirer.prompt([
        {
          type: 'confirm',
          name: 'create',
          message: 'Create a new GitHub repository?',
          default: true,
        },
      ]);

      if (createNew.create) {
        repoUrl = await this.createGitHubRepo();
      } else {
        const answers = await inquirer.prompt([
          {
            type: 'input',
            name: 'url',
            message: 'Enter your GitHub repository URL:',
            validate: (input: string) => validateRepoUrl(input) || 'Invalid GitHub URL',
          },
        ]);
        repoUrl = answers.url;
      }

      spinner.start('Adding remote...');
    }

    if (!repoUrl) {
      throw new GitPushError('NO_REMOTE', 'Repository URL is required');
    }

    repoUrl = normalizeRepoUrl(repoUrl);

    if (!validateRepoUrl(repoUrl)) {
      throw new GitPushError('INVALID_REPO_URL', `Invalid repository URL: ${repoUrl}`);
    }

    await this.git.addRemote('origin', repoUrl);
    spinner.succeed(chalk.green(`✓ Remote added: ${repoUrl}`));
  }

  private async createGitHubRepo(): Promise<string> {
    const token = await this.config.getGitHubToken();

    if (!token) {
      const answers = await inquirer.prompt([
        {
          type: 'password',
          name: 'token',
          message: 'Enter your GitHub Personal Access Token:',
          mask: '*',
        },
      ]);

      if (!answers.token) {
        throw new GitPushError('AUTH_FAILED', 'GitHub token required to create repository');
      }

      this.github.setToken(answers.token);
      await this.config.saveGitHubToken(answers.token);
    } else {
      this.github.setToken(token);
    }

    const isValid = await this.github.validateToken();
    if (!isValid) {
      throw new GitPushError('AUTH_FAILED', 'Invalid GitHub token');
    }

    const defaultRepoName = this.options.repoName || this.options.projectPath.split('/').pop() || 'my-repo';

    let repoName = defaultRepoName;
    let description = '';
    let isPrivate = this.options.isPrivate || false;

    if (!this.options.skipPrompts) {
      const answers = await inquirer.prompt([
        {
          type: 'input',
          name: 'name',
          message: 'Repository name:',
          default: defaultRepoName,
        },
        {
          type: 'input',
          name: 'description',
          message: 'Description (optional):',
        },
        {
          type: 'confirm',
          name: 'private',
          message: 'Make it private?',
          default: isPrivate,
        },
      ]);

      repoName = answers.name;
      description = answers.description;
      isPrivate = answers.private;
    }

    const spinner = ora('Creating repository on GitHub...').start();
    const repo = await this.github.createRepository({
      name: repoName,
      description: description || undefined,
      private: isPrivate,
    });

    spinner.succeed(chalk.green(`✓ Repository created: ${repo.htmlUrl}`));
    return repo.url;
  }

  private async configureGitUser(spinner: any): Promise<void> {
    spinner.text = 'Configuring git user...';

    try {
      const token = await this.config.getGitHubToken();

      if (token) {
        this.github.setToken(token);
        const gitUser = await this.github.getCurrentUser();
        await this.git.configureUser(gitUser.name, `${gitUser.login}@github.com`);
      } else {
        // Use a default or prompt
        const answers = await inquirer.prompt([
          {
            type: 'input',
            name: 'name',
            message: 'Git user name:',
            default: 'GitHub User',
          },
          {
            type: 'input',
            name: 'email',
            message: 'Git user email:',
            default: 'user@github.com',
          },
        ]);
        await this.git.configureUser(answers.name, answers.email);
      }

      spinner.succeed(chalk.green('✓ Git user configured'));
    } catch (error) {
      spinner.warn(chalk.yellow('⚠ Could not configure git user'));
    }
  }

  private async stageChanges(spinner: any): Promise<void> {
    spinner.text = 'Staging changes...';

    const hasChanges = await this.git.hasChanges();

    if (!hasChanges) {
      throw new GitPushError('NOTHING_TO_COMMIT', 'No changes to commit');
    }

    await this.git.stageAll();
    spinner.succeed(chalk.green('✓ Changes staged'));
  }

  private async getCommitMessage(): Promise<string> {
    if (this.options.commitMessage) {
      return this.options.commitMessage;
    }

    if (this.options.skipPrompts) {
      return `Update ${new Date().toISOString().split('T')[0]}`;
    }

    const answers = await inquirer.prompt([
      {
        type: 'input',
        name: 'message',
        message: 'Commit message:',
        default: `Update ${new Date().toISOString().split('T')[0]}`,
        validate: (input: string) => validateCommitMessage(input) || 'Message must be 1-100 characters',
      },
    ]);

    return answers.message;
  }

  private async commitChanges(spinner: any, message: string): Promise<any> {
    spinner.text = `Committing with message: "${message}"...`;
    const commitInfo = await this.git.commit(message);

    if (!commitInfo) {
      throw new GitPushError('COMMIT_FAILED', 'Failed to commit changes');
    }

    spinner.succeed(chalk.green(`✓ Changes committed (${commitInfo.hash.slice(0, 7)})`));
    return commitInfo;
  }

  private async pushChanges(spinner: any): Promise<void> {
    spinner.text = 'Pushing to GitHub...';
    const branch = this.options.branch || (await this.git.getCurrentBranch());
    await this.git.push('origin', branch);
    spinner.succeed(chalk.green('✓ Changes pushed'));
  }
}
