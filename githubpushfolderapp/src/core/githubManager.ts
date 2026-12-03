import { Octokit } from 'octokit';
import { GitPushError, ErrorCodes } from '../utils/errorHandler';
import { exec } from 'child_process';
import { promisify } from 'util';

const execAsync = promisify(exec);

export interface CreateRepoOptions {
  name: string;
  description?: string;
  private?: boolean;
  autoInit?: boolean;
}

export interface Repository {
  name: string;
  url: string;
  owner: string;
  private: boolean;
  htmlUrl: string;
}

export class GitHubManager {
  private octokit: Octokit | null = null;
  private token: string | null = null;

  constructor(token?: string) {
    this.token = token || null;
    if (this.token) {
      this.octokit = new Octokit({ auth: this.token });
    }
  }

  setToken(token: string): void {
    this.token = token;
    this.octokit = new Octokit({ auth: token });
  }

  isAuthenticated(): boolean {
    return !!this.octokit;
  }

  async validateToken(): Promise<boolean> {
    if (!this.octokit) return false;

    try {
      await this.octokit.rest.users.getAuthenticated();
      return true;
    } catch (error) {
      return false;
    }
  }

  async getCurrentUser(): Promise<{ login: string; id: number; name: string }> {
    if (!this.octokit) {
      throw new GitPushError(
        ErrorCodes.AUTH_FAILED,
        'Not authenticated with GitHub'
      );
    }

    try {
      const { data } = await this.octokit.rest.users.getAuthenticated();
      return {
        login: data.login,
        id: data.id,
        name: data.name || data.login,
      };
    } catch (error) {
      throw new GitPushError(
        ErrorCodes.GITHUB_API_ERROR,
        'Failed to get authenticated user',
        String(error)
      );
    }
  }

  async createRepository(options: CreateRepoOptions): Promise<Repository> {
    if (!this.octokit) {
      throw new GitPushError(
        ErrorCodes.AUTH_FAILED,
        'Not authenticated with GitHub'
      );
    }

    try {
      const { data } = await this.octokit.rest.repos.createForAuthenticatedUser({
        name: options.name,
        description: options.description || '',
        private: options.private || false,
        auto_init: options.autoInit || false,
      });

      return {
        name: data.name,
        url: data.clone_url,
        owner: data.owner.login,
        private: data.private,
        htmlUrl: data.html_url,
      };
    } catch (error) {
      const errorMsg = String(error);
      if (errorMsg.includes('already exists')) {
        throw new GitPushError(
          ErrorCodes.GITHUB_API_ERROR,
          'Repository already exists on GitHub'
        );
      }
      throw new GitPushError(
        ErrorCodes.GITHUB_API_ERROR,
        'Failed to create repository',
        errorMsg
      );
    }
  }

  async repositoryExists(owner: string, repo: string): Promise<boolean> {
    if (!this.octokit) return false;

    try {
      await this.octokit.rest.repos.get({ owner, repo });
      return true;
    } catch (error) {
      return false;
    }
  }

  async getRepositoryUrl(owner: string, repo: string): Promise<string> {
    if (!this.octokit) {
      throw new GitPushError(
        ErrorCodes.AUTH_FAILED,
        'Not authenticated with GitHub'
      );
    }

    try {
      const { data } = await this.octokit.rest.repos.get({ owner, repo });
      return data.clone_url;
    } catch (error) {
      throw new GitPushError(
        ErrorCodes.GITHUB_API_ERROR,
        'Failed to get repository URL',
        String(error)
      );
    }
  }

  async tryGitHubCLI(): Promise<{ username: string; token?: string } | null> {
    try {
      const { stdout: userInfo } = await execAsync('gh api user -q ".login"');

      return {
        username: userInfo.trim(),
      };
    } catch (error) {
      return null;
    }
  }
}
