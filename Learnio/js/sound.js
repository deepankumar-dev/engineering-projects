class SoundManager {
    constructor() {
        this.audioContext = null;
        this.initialized = false;
    }

    // Initialize on first user interaction
    init() {
        if (this.initialized) return;
        const audioContext = new (window.AudioContext || window.webkitAudioContext)();
        if (audioContext.state === 'suspended') {
            audioContext.resume();
        }
        this.audioContext = audioContext;
        this.initialized = true;
    }

    // Play a beep sound: frequency, duration, volume
    playBeep(frequency, duration, volume = 0.3) {
        if (!this.initialized) this.init();

        const ctx = this.audioContext;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();

        osc.connect(gain);
        gain.connect(ctx.destination);

        osc.frequency.value = frequency;
        osc.type = 'sine';

        gain.gain.setValueAtTime(volume, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + duration);

        osc.start(ctx.currentTime);
        osc.stop(ctx.currentTime + duration);
    }

    playCorrect() {
        // Happy ascending beep: 3 notes
        this.playBeep(523, 0.1, 0.3);   // C5
        setTimeout(() => this.playBeep(659, 0.1, 0.3), 110);   // E5
        setTimeout(() => this.playBeep(784, 0.2, 0.3), 220);   // G5
    }

    playWrong() {
        // Sad descending beep: 2 notes
        this.playBeep(400, 0.15, 0.3);  // G3
        setTimeout(() => this.playBeep(300, 0.2, 0.3), 160);  // D3
    }

    playGameOver() {
        // Game over: low rumble
        this.playBeep(150, 0.3, 0.4);
        setTimeout(() => this.playBeep(130, 0.3, 0.4), 320);
    }

    playVictory() {
        // Victory fanfare: ascending notes
        this.playBeep(523, 0.1, 0.3);   // C5
        setTimeout(() => this.playBeep(587, 0.1, 0.3), 110);   // D5
        setTimeout(() => this.playBeep(659, 0.1, 0.3), 220);   // E5
        setTimeout(() => this.playBeep(784, 0.3, 0.3), 330);   // G5
    }
}

const soundManager = new SoundManager();
