// Global application state and view routing
class AppState {
    constructor() {
        this.score = 0;
        this.correctAnswers = 0;
        this.incorrectAnswers = 0;
        this.streak = 0;
        this.accuracy = 0;
    }

    updateFromGameResult(result) {
        this.score += result.score;
        if (result.correct !== undefined) this.correctAnswers += result.correct;
        if (result.incorrect !== undefined) this.incorrectAnswers += result.incorrect;
        this.streak = result.streak;

        const total = this.correctAnswers + this.incorrectAnswers;
        this.accuracy = total > 0 ? Math.round((this.correctAnswers / total) * 100) : 0;
    }

    getDisplayStats() {
        return {
            score: this.score,
            accuracy: this.accuracy,
            streak: this.streak
        };
    }
}

// Application controller
class LearNioApp {
    constructor() {
        this.appState = new AppState();
        this.snakeGame = null;
        this.flashcardGame = null;
        this.currentGameResult = null;

        this.initializeUI();
        this.attachEventListeners();
        this.showMenu();
    }

    initializeUI() {
        // Initialize games
        this.snakeGame = new SnakeMathGame('gameCanvas');
        this.flashcardGame = new FlashcardBattle();
    }

    attachEventListeners() {
        // Menu buttons
        document.getElementById('playSnakeBtn').addEventListener('click', () => this.startSnakeGame());
        document.getElementById('playFlashcardBtn').addEventListener('click', () => this.startFlashcardGame());

        // Back buttons
        document.getElementById('backFromSnakeBtn').addEventListener('click', () => this.handleGameEnd());
        document.getElementById('backFromFlashcardBtn').addEventListener('click', () => this.handleGameEnd());

        // Results screen buttons
        document.getElementById('playAgainBtn').addEventListener('click', () => this.playAgain());
        document.getElementById('menuFromResultsBtn').addEventListener('click', () => this.showMenu());
    }

    showMenu() {
        this.hideAllScreens();
        document.getElementById('menuScreen').classList.add('active');
        this.updateMenuStats();

        // Clean up games
        if (this.snakeGame && this.snakeGame.isRunning) this.snakeGame.stop();
        if (this.flashcardGame && this.flashcardGame.isRunning) this.flashcardGame.stop();
    }

    startSnakeGame() {
        this.hideAllScreens();
        document.getElementById('snakeScreen').classList.add('active');

        // Reset game instance
        this.snakeGame = new SnakeMathGame('gameCanvas');
        this.snakeGame.start();

        // Intercept back button to capture game result
        document.getElementById('backFromSnakeBtn').onclick = () => {
            const result = this.snakeGame.endGame();
            if (result) {
                this.currentGameResult = result;
                this.showResults(result);
            } else {
                this.showMenu();
            }
        };
    }

    startFlashcardGame() {
        this.hideAllScreens();
        document.getElementById('flashcardScreen').classList.add('active');

        // Reset game instance
        this.flashcardGame = new FlashcardBattle();
        this.flashcardGame.start();
        this.flashcardGame.updateHUD();

        // Intercept back button to capture game result
        document.getElementById('backFromFlashcardBtn').onclick = () => {
            const result = this.flashcardGame.endBattle();
            if (result) {
                this.currentGameResult = result;
                this.showResults(result);
            } else {
                this.showMenu();
            }
        };
    }

    handleGameEnd() {
        // This is called if user clicks back button during game
        if (this.snakeGame && this.snakeGame.isRunning) {
            const result = this.snakeGame.endGame();
            if (result) {
                this.currentGameResult = result;
                this.showResults(result);
            } else {
                this.showMenu();
            }
        } else if (this.flashcardGame && this.flashcardGame.isRunning) {
            const result = this.flashcardGame.endBattle();
            if (result) {
                this.currentGameResult = result;
                this.showResults(result);
            } else {
                this.showMenu();
            }
        } else {
            this.showMenu();
        }
    }

    showResults(result) {
        this.hideAllScreens();
        document.getElementById('resultsScreen').classList.add('active');

        // Update state from game result
        this.appState.updateFromGameResult(result);

        // Display results
        const title = result.gameMode === 'snake' ? '🐍 Snake Math Results' : '⚔️ Battle Results';
        document.getElementById('resultsTitle').textContent = title;

        const correct = result.correct || Math.floor(result.score / 10);
        const accuracy = result.accuracy !== undefined ? result.accuracy : 0;

        document.getElementById('resultScore').textContent = result.score;
        document.getElementById('resultStreak').textContent = result.streak;
        document.getElementById('resultAccuracy').textContent = accuracy + '%';
    }

    playAgain() {
        if (this.currentGameResult && this.currentGameResult.gameMode === 'snake') {
            this.startSnakeGame();
        } else {
            this.startFlashcardGame();
        }
    }

    updateMenuStats() {
        const stats = this.appState.getDisplayStats();
        document.getElementById('statsScore').textContent = stats.score;
        document.getElementById('statsAccuracy').textContent = stats.accuracy + '%';
        document.getElementById('statsStreak').textContent = stats.streak;
    }

    hideAllScreens() {
        const screens = document.querySelectorAll('.screen');
        screens.forEach(screen => screen.classList.remove('active'));
    }
}

// Initialize app on page load
document.addEventListener('DOMContentLoaded', () => {
    window.app = new LearNioApp();
});
