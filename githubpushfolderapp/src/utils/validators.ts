import { GitPushError, ErrorCodes } from './errorHandler';

export function validateRepoUrl(url: string): boolean {
  const githubUrlRegex = /^(https?:\/\/)?(www\.)?github\.com\/[\w\-]+\/[\w\-]+(.git)?$/i;
  const sshRegex = /^git@github\.com:[\w\-]+\/[\w\-]+(.git)?$/i;

  return githubUrlRegex.test(url) || sshRegex.test(url);
}

export function normalizeRepoUrl(url: string): string {
  url = url.trim();

  if (!url.endsWith('.git')) {
    url += '.git';
  }

  if (url.startsWith('git@github.com:')) {
    url = `https://github.com/${url.slice(15)}`;
  }

  if (!url.startsWith('https://')) {
    url = `https://${url}`;
  }

  return url;
}

export function validateCommitMessage(message: string): boolean {
  return message.trim().length > 0 && message.length <= 100;
}

export function validateBranchName(branch: string): boolean {
  const branchRegex = /^[a-zA-Z0-9\-_.\/]+$/;
  return branchRegex.test(branch) && !branch.endsWith('.lock');
}

export function isValidPath(path: string): boolean {
  const invalidChars = /[<>:"|?*]/;
  return !invalidChars.test(path);
}

export function isValidDirectoryPath(dirPath: string): boolean {
  if (!isValidPath(dirPath)) {
    throw new GitPushError(ErrorCodes.INVALID_PATH, `Invalid directory path: ${dirPath}`);
  }
  return true;
}
