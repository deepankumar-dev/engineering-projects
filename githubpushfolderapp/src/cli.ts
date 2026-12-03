#!/usr/bin/env node

import { Command } from 'commander';
import chalk from 'chalk';
import path from 'path';
import fs from 'fs';
import { PushWorkflow } from './workflows/pushWorkflow';
import { ConfigManager } from './core/configManager';
import { handleError } from './utils/errorHandler';

const program = new Command();

program
  .name('github-push')
  .description('Automate pushing a local project folder to GitHub')
  .version('1.0.0');

program
  .command('push [projectPath]')
  .option('-u, --url <url>', 'GitHub repository URL')
  .option('-m, --message <message>', 'Commit message')
  .option('-b, --branch <branch>', 'Branch name (default: main)')
  .option('--create', 'Create a new GitHub repository if none exists')
  .option('--repo-name <name>', 'Custom repository name (when creating)')
  .option('--private', 'Make repository private (when creating)')
  .option('--skip-prompts', 'Skip interactive prompts')
  .description('Push a project to GitHub')
  .action(async (projectPath: string | undefined, options: any) => {
    try {
      const resolvedPath = projectPath ? path.resolve(projectPath) : process.cwd();

      if (!fs.existsSync(resolvedPath)) {
        throw new Error(`Directory not found: ${resolvedPath}`);
      }

      if (!fs.statSync(resolvedPath).isDirectory()) {
        throw new Error(`Not a directory: ${resolvedPath}`);
      }

      console.log(chalk.cyan.bold('\n🚀 GitHub Push CLI\n'));
      console.log(chalk.gray(`Project path: ${resolvedPath}`));
      console.log();

      const workflow = new PushWorkflow({
        projectPath: resolvedPath,
        repoUrl: options.url,
        commitMessage: options.message,
        branch: options.branch || 'main',
        createRepo: options.create,
        repoName: options.repoName,
        isPrivate: options.private,
        skipPrompts: options.skipPrompts,
      });

      await workflow.execute();
    } catch (error) {
      handleError(error);
    }
  });

program
  .command('config')
  .description('Manage configuration')
  .addCommand(
    new Command('token')
      .option('--set <token>', 'Set GitHub token')
      .option('--delete', 'Delete stored token')
      .option('--show', 'Show current token (masked)')
      .description('Manage GitHub token')
      .action(async (options: any) => {
        try {
          const config = new ConfigManager();

          if (options.set) {
            await config.saveGitHubToken(options.set);
            console.log(chalk.green('✓ Token saved'));
          } else if (options.delete) {
            await config.deleteGitHubToken();
            console.log(chalk.green('✓ Token deleted'));
          } else if (options.show) {
            const token = await config.getGitHubToken();
            if (token) {
              const masked = '*'.repeat(token.length - 4) + token.slice(-4);
              console.log(chalk.yellow(`Token: ${masked}`));
            } else {
              console.log(chalk.yellow('No token configured'));
            }
          } else {
            const token = await config.getGitHubToken();
            if (token) {
              console.log(chalk.green('✓ Token is configured'));
            } else {
              console.log(chalk.yellow('⚠ No token configured'));
            }
          }
        } catch (error) {
          handleError(error);
        }
      })
  );

program
  .command('help-setup')
  .description('Show setup instructions')
  .action(() => {
    console.log(chalk.cyan.bold('\n📋 GitHub Push CLI - Setup Guide\n'));

    console.log(chalk.bold('1. Authentication'));
    console.log('   Option A: Use GitHub CLI (gh)');
    console.log('   $ gh auth login');
    console.log();
    console.log('   Option B: Use Personal Access Token');
    console.log('   $ github-push config token --set <your-token>');
    console.log();

    console.log(chalk.bold('2. Push a Project'));
    console.log('   $ github-push push /path/to/project');
    console.log();

    console.log(chalk.bold('3. Create and Push'));
    console.log('   $ github-push push /path/to/project --create');
    console.log();

    console.log(chalk.bold('4. With Custom Message'));
    console.log('   $ github-push push /path/to/project -m "Initial commit"');
    console.log();
  });

program.parse(process.argv);

if (!process.argv.slice(2).length) {
  program.outputHelp();
}
