class SnakeMathGame {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        this.ctx = this.canvas.getContext('2d');
        this.gridSize = 20;
        this.gridWidth = this.canvas.width / this.gridSize;
        this.gridHeight = this.canvas.height / this.gridSize;

        this.snake = [];
        this.pellets = [];
        this.currentQuestion = null;
        this.tickRate = 100;
        this.gameLoopId = null;
        this.score = 0;
        this.streak = 0;
        this.startTime = 0;
        this.elapsedSeconds = 0;
        this.isRunning = false;

        this.setupEventListeners();
    }

    setupEventListeners() {
        this.keyHandler = (e) => this.handleKeyPress(e);
        document.addEventListener('keydown', this.keyHandler);
    }

    handleKeyPress(e) {
        if (!this.isRunning) return;

        const key = e.key.toLowerCase();
        if (key === 'arrowup' && this.direction.y === 0) this.nextDirection = { x: 0, y: -1 };
        if (key === 'arrowdown' && this.direction.y === 0) this.nextDirection = { x: 0, y: 1 };
        if (key === 'arrowleft' && this.direction.x === 0) this.nextDirection = { x: -1, y: 0 };
        if (key === 'arrowright' && this.direction.x === 0) this.nextDirection = { x: 1, y: 0 };
    }

    start() {
        this.isRunning = true;
        this.snake = [{ x: 10, y: 10 }];
        this.direction = { x: 1, y: 0 };
        this.nextDirection = { x: 1, y: 0 };
        this.score = 0;
        this.streak = 0;
        this.startTime = Date.now();

        this.generateNewQuestion();
        this.generatePellets();

        this.gameLoopId = setInterval(() => this.gameLoop(), this.tickRate);
    }

    stop() {
        this.isRunning = false;
        if (this.gameLoopId) clearInterval(this.gameLoopId);
        document.removeEventListener('keydown', this.keyHandler);
    }

    generateNewQuestion() {
        this.currentQuestion = QuestionGenerator.generateMathQuestion(this.score);
        document.getElementById('snakeQuestion').textContent =
            `What is ${this.currentQuestion.question}`;
    }

    generatePellets() {
        this.pellets = [];
        const correctAnswerIdx = Math.floor(Math.random() * 4);

        for (let i = 0; i < 4; i++) {
            let x, y, overlaps;
            do {
                overlaps = false;
                x = Math.floor(Math.random() * this.gridWidth);
                y = Math.floor(Math.random() * this.gridHeight);

                // Avoid snake body
                for (let segment of this.snake) {
                    if (segment.x === x && segment.y === y) overlaps = true;
                }
                // Avoid other pellets
                for (let pellet of this.pellets) {
                    if (pellet.x === x && pellet.y === y) overlaps = true;
                }
            } while (overlaps);

            const value = i === correctAnswerIdx ?
                this.currentQuestion.answer :
                this.currentQuestion.options.find(o => o !== this.currentQuestion.answer);

            this.pellets.push({ x, y, value, isCorrect: i === correctAnswerIdx });
        }
    }

    gameLoop() {
        this.updateGameState();
        this.checkCollisions();
        this.draw();
        this.updateHUD();
    }

    updateGameState() {
        this.direction = this.nextDirection;

        // Move snake head
        const head = this.snake[0];
        const newHead = {
            x: head.x + this.direction.x,
            y: head.y + this.direction.y
        };

        // Wall collision (game over)
        if (newHead.x < 0 || newHead.x >= this.gridWidth ||
            newHead.y < 0 || newHead.y >= this.gridHeight) {
            this.endGame();
            return;
        }

        // Self collision (game over)
        for (let segment of this.snake) {
            if (newHead.x === segment.x && newHead.y === segment.y) {
                this.endGame();
                return;
            }
        }

        this.snake.unshift(newHead);

        // Check pellet collision
        let pelletEaten = false;
        for (let i = 0; i < this.pellets.length; i++) {
            if (newHead.x === this.pellets[i].x && newHead.y === this.pellets[i].y) {
                pelletEaten = true;
                const isCorrect = this.pellets[i].isCorrect;

                if (isCorrect) {
                    this.score += 10;
                    this.streak++;
                    soundManager.playCorrect();
                } else {
                    this.score = Math.max(0, this.score - 2);
                    this.streak = 0;
                    soundManager.playWrong();
                    this.snake.pop(); // Don't grow on wrong answer
                }

                this.generateNewQuestion();
                this.generatePellets();
                break;
            }
        }

        // If no pellet eaten, remove tail (normal movement)
        if (!pelletEaten) {
            this.snake.pop();
        }

        // Difficulty scaling: faster snake as score increases
        const newTickRate = Math.max(60, 100 - Math.floor(this.score / 100) * 5);
        if (newTickRate !== this.tickRate) {
            this.tickRate = newTickRate;
            clearInterval(this.gameLoopId);
            this.gameLoopId = setInterval(() => this.gameLoop(), this.tickRate);
        }
    }

    checkCollisions() {
        // Collision detection is already handled in updateGameState
    }

    draw() {
        // Clear canvas
        this.ctx.fillStyle = '#1a1f2e';
        this.ctx.fillRect(0, 0, this.canvas.width, this.canvas.height);

        // Draw grid (optional, light background)
        this.ctx.strokeStyle = 'rgba(255,255,255,0.05)';
        this.ctx.lineWidth = 0.5;
        for (let i = 0; i <= this.gridWidth; i++) {
            this.ctx.beginPath();
            this.ctx.moveTo(i * this.gridSize, 0);
            this.ctx.lineTo(i * this.gridSize, this.canvas.height);
            this.ctx.stroke();
        }
        for (let i = 0; i <= this.gridHeight; i++) {
            this.ctx.beginPath();
            this.ctx.moveTo(0, i * this.gridSize);
            this.ctx.lineTo(this.canvas.width, i * this.gridSize);
            this.ctx.stroke();
        }

        // Draw snake
        for (let i = 0; i < this.snake.length; i++) {
            const segment = this.snake[i];
            if (i === 0) {
                this.ctx.fillStyle = '#3b82f6'; // Head
            } else {
                this.ctx.fillStyle = '#06b6d4'; // Body
            }
            this.ctx.fillRect(
                segment.x * this.gridSize + 1,
                segment.y * this.gridSize + 1,
                this.gridSize - 2,
                this.gridSize - 2
            );
        }

        // Draw pellets
        for (let pellet of this.pellets) {
            // Draw circle background
            this.ctx.fillStyle = pellet.isCorrect ? '#10b981' : '#ef4444';
            this.ctx.beginPath();
            this.ctx.arc(
                (pellet.x + 0.5) * this.gridSize,
                (pellet.y + 0.5) * this.gridSize,
                this.gridSize / 2 - 2,
                0,
                Math.PI * 2
            );
            this.ctx.fill();

            // Draw number
            this.ctx.fillStyle = '#0f172a';
            this.ctx.font = 'bold 14px sans-serif';
            this.ctx.textAlign = 'center';
            this.ctx.textBaseline = 'middle';
            this.ctx.fillText(
                pellet.value.toString(),
                (pellet.x + 0.5) * this.gridSize,
                (pellet.y + 0.5) * this.gridSize
            );
        }
    }

    updateHUD() {
        document.getElementById('snakeScore').textContent = this.score;
        document.getElementById('snakeStreak').textContent = this.streak;
        const elapsed = Math.floor((Date.now() - this.startTime) / 1000);
        document.getElementById('snakeTimer').textContent = elapsed;
    }

    endGame() {
        this.stop();
        soundManager.playGameOver();
        return {
            score: this.score,
            streak: this.streak,
            correct: this.score / 10 | 0, // Rough estimate
            gameMode: 'snake'
        };
    }
}
