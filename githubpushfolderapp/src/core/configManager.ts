import os from 'os';
import path from 'path';
import fs from 'fs';
import dotenv from 'dotenv';
import chalk from 'chalk';

let keytar: any = null;
try {
  keytar = require('keytar');
} catch (e) {
  console.warn(chalk.yellow('⚠ Keytar not available - tokens will be stored in .env (less secure)'));
}

const SERVICE_NAME = 'github-push-cli';
const ACCOUNT_NAME = 'github_token';
const CONFIG_DIR = path.join(os.homedir(), '.github-push-cli');
const ENV_FILE = path.join(CONFIG_DIR, '.env');

export class ConfigManager {
  constructor() {
    this.ensureConfigDir();
    this.loadEnv();
  }

  private ensureConfigDir(): void {
    if (!fs.existsSync(CONFIG_DIR)) {
      fs.mkdirSync(CONFIG_DIR, { recursive: true });
    }
  }

  private loadEnv(): void {
    if (fs.existsSync(ENV_FILE)) {
      dotenv.config({ path: ENV_FILE });
    }
  }

  async getGitHubToken(): Promise<string | null> {
    const disableKeychain = process.env.DISABLE_KEYCHAIN === 'true';

    if (!disableKeychain && keytar) {
      try {
        return await keytar.getPassword(SERVICE_NAME, ACCOUNT_NAME);
      } catch (e) {
        console.warn(chalk.yellow('⚠ Could not retrieve token from keychain'));
      }
    }

    return process.env.GITHUB_TOKEN || null;
  }

  async saveGitHubToken(token: string): Promise<void> {
    const disableKeychain = process.env.DISABLE_KEYCHAIN === 'true';

    if (!disableKeychain && keytar) {
      try {
        await keytar.setPassword(SERVICE_NAME, ACCOUNT_NAME, token);
        console.log(chalk.green('✓ Token saved securely to system keychain'));
        return;
      } catch (e) {
        console.warn(chalk.yellow('⚠ Could not save token to keychain, using .env file'));
      }
    }

    this.saveToEnvFile('GITHUB_TOKEN', token);
  }

  async deleteGitHubToken(): Promise<void> {
    const disableKeychain = process.env.DISABLE_KEYCHAIN === 'true';

    if (!disableKeychain && keytar) {
      try {
        await keytar.deletePassword(SERVICE_NAME, ACCOUNT_NAME);
      } catch (e) {
        console.warn(chalk.yellow('⚠ Could not delete token from keychain'));
      }
    }

    this.removeFromEnvFile('GITHUB_TOKEN');
  }

  getGitHubUsername(): string | null {
    return process.env.GITHUB_USERNAME || null;
  }

  saveGitHubUsername(username: string): void {
    this.saveToEnvFile('GITHUB_USERNAME', username);
  }

  private saveToEnvFile(key: string, value: string): void {
    const envContent = fs.existsSync(ENV_FILE) ? fs.readFileSync(ENV_FILE, 'utf-8') : '';
    const lines = envContent.split('\n').filter(line => !line.startsWith(`${key}=`));
    lines.push(`${key}=${value}`);
    fs.writeFileSync(ENV_FILE, lines.join('\n'), 'utf-8');
    process.env[key] = value;
  }

  private removeFromEnvFile(key: string): void {
    if (!fs.existsSync(ENV_FILE)) return;
    const envContent = fs.readFileSync(ENV_FILE, 'utf-8');
    const lines = envContent.split('\n').filter(line => !line.startsWith(`${key}=`));
    fs.writeFileSync(ENV_FILE, lines.join('\n'), 'utf-8');
    delete process.env[key];
  }

  getConfigPath(): string {
    return CONFIG_DIR;
  }
}
