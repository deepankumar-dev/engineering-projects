import { GitManager } from '../src/core/gitManager';
import fs from 'fs';
import path from 'path';
import os from 'os';

describe('GitManager', () => {
  let tempDir: string;
  let gitManager: GitManager;

  beforeEach(() => {
    tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'git-test-'));
    gitManager = new GitManager(tempDir);
  });

  afterEach(() => {
    if (fs.existsSync(tempDir)) {
      fs.rmSync(tempDir, { recursive: true });
    }
  });

  describe('isRepository', () => {
    it('should return false for non-git directory', async () => {
      const isRepo = await gitManager.isRepository();
      expect(isRepo).toBe(false);
    });

    it('should return true after initialization', async () => {
      await gitManager.initRepository();
      const isRepo = await gitManager.isRepository();
      expect(isRepo).toBe(true);
    });
  });

  describe('initRepository', () => {
    it('should initialize a git repository', async () => {
      await gitManager.initRepository();
      const gitDir = path.join(tempDir, '.git');
      expect(fs.existsSync(gitDir)).toBe(true);
    });
  });

  describe('Remote operations', () => {
    beforeEach(async () => {
      await gitManager.initRepository();
    });

    it('should add a remote', async () => {
      await gitManager.addRemote('origin', 'https://github.com/test/repo.git');
      const hasRemote = await gitManager.hasRemote('origin');
      expect(hasRemote).toBe(true);
    });

    it('should get remote URL', async () => {
      const testUrl = 'https://github.com/test/repo.git';
      await gitManager.addRemote('origin', testUrl);
      const url = await gitManager.getRemoteUrl('origin');
      expect(url).toBe(testUrl);
    });

    it('should detect when no remote exists', async () => {
      const hasRemote = await gitManager.hasRemote('origin');
      expect(hasRemote).toBe(false);
    });
  });

  describe('Branch operations', () => {
    beforeEach(async () => {
      await gitManager.initRepository();
    });

    it('should get current branch', async () => {
      const branch = await gitManager.getCurrentBranch();
      expect(['main', 'master'].includes(branch)).toBe(true);
    });
  });

  describe('Status operations', () => {
    beforeEach(async () => {
      await gitManager.initRepository();
      await gitManager.configureUser('Test User', 'test@example.com');
    });

    it('should detect changes', async () => {
      const testFile = path.join(tempDir, 'test.txt');
      fs.writeFileSync(testFile, 'test content');

      const hasChanges = await gitManager.hasChanges();
      expect(hasChanges).toBe(true);
    });

    it('should stage changes', async () => {
      const testFile = path.join(tempDir, 'test.txt');
      fs.writeFileSync(testFile, 'test content');

      await gitManager.stageAll();

      const status = await gitManager.getStatus();
      expect(status.staged.length).toBeGreaterThan(0);
    });

    it('should handle commit', async () => {
      const testFile = path.join(tempDir, 'test.txt');
      fs.writeFileSync(testFile, 'test content');

      await gitManager.stageAll();
      const commitInfo = await gitManager.commit('Initial commit');

      expect(commitInfo).not.toBeNull();
      expect(commitInfo?.message).toBe('Initial commit');
    });
  });
});
