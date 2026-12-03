import simpleGit, { CheckRepoActions, SimpleGit } from 'simple-git';
import { GitPushError, ErrorCodes } from '../utils/errorHandler';

export interface CommitInfo {
  hash: string;
  message: string;
  author: string;
  date: Date;
}

export class GitManager {
  private git: SimpleGit;

  constructor(repoPath: string) {
    this.git = simpleGit(repoPath);
  }

  async isRepository(): Promise<boolean> {
    try {
      return await this.git.checkIsRepo(CheckRepoActions.IS_REPO_ROOT);
    } catch {
      return false;
    }
  }

  async initRepository(): Promise<void> {
    try {
      await this.git.init();
    } catch (error) {
      throw new GitPushError(
        ErrorCodes.GIT_INIT_FAILED,
        'Failed to initialize git repository',
        String(error)
      );
    }
  }

  async hasRemote(remoteName: string = 'origin'): Promise<boolean> {
    try {
      const remotes = await this.git.getRemotes();
      return remotes.some(r => r.name === remoteName);
    } catch (error) {
      return false;
    }
  }

  async addRemote(remoteName: string, url: string): Promise<void> {
    try {
      await this.git.addRemote(remoteName, url);
    } catch (error) {
      const errorMsg = String(error);
      if (errorMsg.includes('already exists')) {
        throw new GitPushError(
          ErrorCodes.REMOTE_ADD_FAILED,
          `Remote '${remoteName}' already exists`
        );
      }
      throw new GitPushError(
        ErrorCodes.REMOTE_ADD_FAILED,
        'Failed to add remote',
        errorMsg
      );
    }
  }

  async getRemoteUrl(remoteName: string = 'origin'): Promise<string | null> {
    try {
      const remotes = await this.git.getRemotes(true);
      const remote = remotes.find(r => r.name === remoteName);
      return remote?.refs.fetch || null;
    } catch {
      return null;
    }
  }

  async stageAll(): Promise<void> {
    try {
      await this.git.add('.');
    } catch (error) {
      throw new GitPushError(
        ErrorCodes.STAGE_FAILED,
        'Failed to stage changes',
        String(error)
      );
    }
  }

  async getStatus(): Promise<{
    staged: string[];
    unstaged: string[];
    untracked: string[];
  }> {
    try {
      const status = await this.git.status();
      return {
        staged: status.staged || [],
        unstaged: status.modified || [],
        untracked: status.not_added,
      };
    } catch (error) {
      return { staged: [], unstaged: [], untracked: [] };
    }
  }

  async hasChanges(): Promise<boolean> {
    try {
      const status = await this.getStatus();
      return status.staged.length > 0 || status.unstaged.length > 0 || status.untracked.length > 0;
    } catch {
      return false;
    }
  }

  async commit(message: string): Promise<CommitInfo | null> {
    try {
      const result = await this.git.commit(message);
      if (!result.commit) {
        return null;
      }

      return {
        hash: result.commit,
        message: message,
        author: 'Unknown',
        date: new Date(),
      };
    } catch (error) {
      const errorMsg = String(error);
      if (errorMsg.includes('nothing to commit')) {
        throw new GitPushError(
          ErrorCodes.NOTHING_TO_COMMIT,
          'No changes to commit. Your working directory is clean.'
        );
      }
      throw new GitPushError(
        ErrorCodes.COMMIT_FAILED,
        'Failed to commit changes',
        errorMsg
      );
    }
  }

  async getCurrentBranch(): Promise<string> {
    try {
      const branch = await this.git.revparse(['--abbrev-ref', 'HEAD']);
      return branch.trim();
    } catch (error) {
      return 'main';
    }
  }

  async push(
    remoteName: string = 'origin',
    branch?: string,
    forceWithLease: boolean = false
  ): Promise<{ success: boolean; output: string }> {
    try {
      const currentBranch = branch || (await this.getCurrentBranch());
      const args = [remoteName, currentBranch];

      if (forceWithLease) {
        args.push('--force-with-lease');
      } else {
        args.push('-u');
      }

      const result = await this.git.push(args);
      return {
        success: true,
        output: result?.toString() || 'Pushed successfully',
      };
    } catch (error) {
      const errorMsg = String(error);

      if (errorMsg.includes('fatal: unable to access')) {
        throw new GitPushError(
          ErrorCodes.AUTH_FAILED,
          'Authentication failed. Check your token/SSH key.'
        );
      }
      if (errorMsg.includes('non-fast-forward')) {
        throw new GitPushError(
          ErrorCodes.NON_FAST_FORWARD,
          'Non-fast-forward push rejected. Remote has diverged from local.'
        );
      }
      if (errorMsg.includes('CONFLICT')) {
        throw new GitPushError(
          ErrorCodes.MERGE_CONFLICT,
          'Merge conflict detected. Resolve conflicts and try again.'
        );
      }

      throw new GitPushError(
        ErrorCodes.PUSH_FAILED,
        'Failed to push changes',
        errorMsg
      );
    }
  }

  async configureUser(name: string, email: string): Promise<void> {
    try {
      await this.git.addConfig('user.name', name, false);
      await this.git.addConfig('user.email', email, false);
    } catch (error) {
      throw new GitPushError(
        ErrorCodes.CONFIG_ERROR,
        'Failed to configure git user',
        String(error)
      );
    }
  }

  async getLastCommit(): Promise<CommitInfo | null> {
    try {
      const log = await this.git.log(['-1']);
      if (!log.latest) return null;

      return {
        hash: log.latest.hash,
        message: log.latest.message,
        author: log.latest.author_name,
        date: new Date(log.latest.date),
      };
    } catch {
      return null;
    }
  }
}
