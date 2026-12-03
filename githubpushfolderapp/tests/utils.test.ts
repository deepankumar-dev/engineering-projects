import {
  validateRepoUrl,
  normalizeRepoUrl,
  validateCommitMessage,
  validateBranchName,
} from '../src/utils/validators';
import { detectProjectType } from '../src/utils/gitignore';
import fs from 'fs';
import path from 'path';
import os from 'os';

describe('Validators', () => {
  describe('validateRepoUrl', () => {
    it('should validate HTTPS GitHub URLs', () => {
      expect(validateRepoUrl('https://github.com/user/repo')).toBe(true);
      expect(validateRepoUrl('https://github.com/user/repo.git')).toBe(true);
    });

    it('should validate SSH GitHub URLs', () => {
      expect(validateRepoUrl('git@github.com:user/repo')).toBe(true);
      expect(validateRepoUrl('git@github.com:user/repo.git')).toBe(true);
    });

    it('should reject invalid URLs', () => {
      expect(validateRepoUrl('not-a-url')).toBe(false);
      expect(validateRepoUrl('https://gitlab.com/user/repo')).toBe(false);
    });
  });

  describe('normalizeRepoUrl', () => {
    it('should add .git suffix if missing', () => {
      expect(normalizeRepoUrl('https://github.com/user/repo')).toBe('https://github.com/user/repo.git');
    });

    it('should convert SSH to HTTPS', () => {
      expect(normalizeRepoUrl('git@github.com:user/repo.git')).toBe('https://github.com/user/repo.git');
    });

    it('should handle URLs with https://', () => {
      expect(normalizeRepoUrl('https://github.com/user/repo.git')).toBe('https://github.com/user/repo.git');
    });
  });

  describe('validateCommitMessage', () => {
    it('should accept valid messages', () => {
      expect(validateCommitMessage('Initial commit')).toBe(true);
      expect(validateCommitMessage('Fix: Update dependencies')).toBe(true);
    });

    it('should reject empty messages', () => {
      expect(validateCommitMessage('')).toBe(false);
      expect(validateCommitMessage('   ')).toBe(false);
    });

    it('should reject messages over 100 characters', () => {
      const longMsg = 'a'.repeat(101);
      expect(validateCommitMessage(longMsg)).toBe(false);
    });
  });

  describe('validateBranchName', () => {
    it('should accept valid branch names', () => {
      expect(validateBranchName('main')).toBe(true);
      expect(validateBranchName('feature/my-feature')).toBe(true);
      expect(validateBranchName('release-v1.0')).toBe(true);
    });

    it('should reject invalid characters', () => {
      expect(validateBranchName('feature branch')).toBe(false);
      expect(validateBranchName('feature@branch')).toBe(false);
    });
  });
});

describe('Project Type Detection', () => {
  it('should detect Node.js projects', () => {
    const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'test-'));
    fs.writeFileSync(path.join(tempDir, 'package.json'), '{}');

    expect(detectProjectType(tempDir)).toBe('node');

    fs.rmSync(tempDir, { recursive: true });
  });

  it('should detect Python projects', () => {
    const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'test-'));
    fs.writeFileSync(path.join(tempDir, 'requirements.txt'), '');

    expect(detectProjectType(tempDir)).toBe('python');

    fs.rmSync(tempDir, { recursive: true });
  });

  it('should return generic for unknown projects', () => {
    const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'test-'));

    expect(detectProjectType(tempDir)).toBe('generic');

    fs.rmSync(tempDir, { recursive: true });
  });
});
