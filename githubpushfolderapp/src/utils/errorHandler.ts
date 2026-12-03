import chalk from 'chalk';

export class GitPushError extends Error {
  constructor(
    public code: string,
    message: string,
    public details?: string
  ) {
    super(message);
    this.name = 'GitPushError';
  }
}

export function handleError(error: unknown): never {
  if (error instanceof GitPushError) {
    console.error(chalk.red.bold(`✗ Error [${error.code}]: ${error.message}`));
    if (error.details) {
      console.error(chalk.gray(error.details));
    }
  } else if (error instanceof Error) {
    console.error(chalk.red.bold(`✗ Error: ${error.message}`));
    if (error.stack) {
      console.error(chalk.gray(error.stack));
    }
  } else {
    console.error(chalk.red.bold(`✗ Unexpected error: ${String(error)}`));
  }
  process.exit(1);
}

export const ErrorCodes = {
  GIT_NOT_INITIALIZED: 'GIT_NOT_INIT',
  GIT_INIT_FAILED: 'GIT_INIT_FAILED',
  NO_REMOTE: 'NO_REMOTE',
  REMOTE_ADD_FAILED: 'REMOTE_ADD_FAILED',
  STAGE_FAILED: 'STAGE_FAILED',
  COMMIT_FAILED: 'COMMIT_FAILED',
  PUSH_FAILED: 'PUSH_FAILED',
  NO_INTERNET: 'NO_INTERNET',
  AUTH_FAILED: 'AUTH_FAILED',
  MERGE_CONFLICT: 'MERGE_CONFLICT',
  NON_FAST_FORWARD: 'NON_FAST_FORWARD',
  NOTHING_TO_COMMIT: 'NOTHING_TO_COMMIT',
  INVALID_REPO_URL: 'INVALID_REPO_URL',
  GITHUB_API_ERROR: 'GITHUB_API_ERROR',
  INVALID_PATH: 'INVALID_PATH',
  CONFIG_ERROR: 'CONFIG_ERROR',
} as const;
