class FlashcardBattle {
    constructor() {
        this.maxHP = 100;
        this.playerHP = this.maxHP;
        this.opponentHP = this.maxHP;

        this.questions = [];
        this.currentQuestionIdx = 0;
        this.currentQuestion = null;

        this.score = 0;
        this.streak = 0;
        this.correct = 0;
        this.incorrect = 0;

        this.timePerQuestion = 10; // seconds
        this.timeRemaining = this.timePerQuestion;
        this.timerIntervalId = null;
        this.isAnswered = false;
        this.isRunning = false;

        this.startTime = 0;
    }

    start() {
        this.isRunning = true;
        this.playerHP = this.maxHP;
        this.opponentHP = this.maxHP;
        this.score = 0;
        this.streak = 0;
        this.correct = 0;
        this.incorrect = 0;
        this.currentQuestionIdx = 0;

        // Get shuffled question bank
        this.questions = QuestionGenerator.getShuffledFlashcardBank();
        this.startTime = Date.now();

        this.loadQuestion();
    }

    stop() {
        this.isRunning = false;
        if (this.timerIntervalId) clearInterval(this.timerIntervalId);
    }

    loadQuestion() {
        if (this.currentQuestionIdx >= this.questions.length) {
            this.currentQuestionIdx = 0;
            this.questions = QuestionGenerator.getShuffledFlashcardBank();
        }

        this.currentQuestion = this.questions[this.currentQuestionIdx];
        this.currentQuestionIdx++;

        this.isAnswered = false;
        this.timeRemaining = this.timePerQuestion;

        // Render question
        document.getElementById('flashcardQuestion').textContent = this.currentQuestion.question;

        // Render answer buttons
        this.renderAnswerButtons();

        // Start timer
        if (this.timerIntervalId) clearInterval(this.timerIntervalId);
        this.timerIntervalId = setInterval(() => this.timerTick(), 100);
    }

    renderAnswerButtons() {
        const answersGrid = document.getElementById('answersGrid');
        answersGrid.innerHTML = '';

        this.currentQuestion.options.forEach((option, idx) => {
            const btn = document.createElement('button');
            btn.className = 'answer-btn';
            btn.textContent = option;
            btn.addEventListener('click', () => this.selectAnswer(idx));
            answersGrid.appendChild(btn);
        });
    }

    selectAnswer(selectedIdx) {
        if (this.isAnswered) return;

        this.isAnswered = true;
        if (this.timerIntervalId) clearInterval(this.timerIntervalId);

        const buttons = document.querySelectorAll('.answer-btn');
        const isCorrect = selectedIdx === this.currentQuestion.correct;

        // Show result
        buttons.forEach((btn, idx) => {
            btn.disabled = true;
            if (idx === this.currentQuestion.correct) {
                btn.classList.add('correct');
            }
            if (idx === selectedIdx && !isCorrect) {
                btn.classList.add('incorrect');
            }
        });

        if (isCorrect) {
            this.correct++;
            this.streak++;
            const damage = 10 + this.streak * 2; // Damage scales with streak
            this.opponentHP = Math.max(0, this.opponentHP - damage);
            soundManager.playCorrect();
            this.score += 10 + (this.streak * 5);
        } else {
            this.incorrect++;
            this.streak = 0;
            const damage = 15;
            this.playerHP = Math.max(0, this.playerHP - damage);
            soundManager.playWrong();
        }

        this.updateHUD();

        // Check for battle end
        if (this.playerHP <= 0 || this.opponentHP <= 0) {
            this.endBattle();
        } else {
            // Load next question after delay
            setTimeout(() => this.loadQuestion(), 1500);
        }
    }

    timerTick() {
        this.timeRemaining -= 0.1;
        this.updateTimerDisplay();

        if (this.timeRemaining <= 0) {
            if (!this.isAnswered) {
                this.isAnswered = true;
                clearInterval(this.timerIntervalId);

                // Timeout = wrong answer
                this.incorrect++;
                this.streak = 0;
                const damage = 15;
                this.playerHP = Math.max(0, this.playerHP - damage);
                soundManager.playWrong();

                // Show correct answer highlight
                const buttons = document.querySelectorAll('.answer-btn');
                buttons.forEach((btn, idx) => {
                    btn.disabled = true;
                    if (idx === this.currentQuestion.correct) {
                        btn.classList.add('correct');
                    }
                });

                this.updateHUD();

                if (this.playerHP <= 0 || this.opponentHP <= 0) {
                    this.endBattle();
                } else {
                    setTimeout(() => this.loadQuestion(), 1500);
                }
            }
        }
    }

    updateTimerDisplay() {
        const timerFill = document.getElementById('timerFill');
        const percentage = Math.max(0, (this.timeRemaining / this.timePerQuestion) * 100);
        timerFill.style.width = percentage + '%';
    }

    updateHUD() {
        document.getElementById('flashcardScore').textContent = this.score;
        document.getElementById('flashcardStreak').textContent = this.streak;

        // Update HP bars
        const playerPercentage = (this.playerHP / this.maxHP) * 100;
        const opponentPercentage = (this.opponentHP / this.maxHP) * 100;

        document.getElementById('playerHp').style.width = playerPercentage + '%';
        document.getElementById('playerHpText').textContent =
            `${Math.max(0, this.playerHP)}/${this.maxHP}`;

        document.getElementById('opponentHp').style.width = opponentPercentage + '%';
        document.getElementById('opponentHpText').textContent =
            `${Math.max(0, this.opponentHP)}/${this.maxHP}`;
    }

    endBattle() {
        this.stop();

        const isWin = this.playerHP > 0;
        if (isWin) {
            soundManager.playVictory();
        } else {
            soundManager.playGameOver();
        }

        const totalQuestions = this.correct + this.incorrect;
        const accuracy = totalQuestions > 0 ?
            Math.round((this.correct / totalQuestions) * 100) : 0;

        return {
            score: this.score,
            streak: this.streak,
            correct: this.correct,
            incorrect: this.incorrect,
            accuracy: accuracy,
            isWin: isWin,
            gameMode: 'flashcard'
        };
    }
}
