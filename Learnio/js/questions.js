// Question Bank and Generators

class QuestionGenerator {
    // Generate snake math questions with difficulty scaling
    static generateMathQuestion(score) {
        // Difficulty increases with score
        const level = Math.floor(score / 50) + 1;
        const maxNum = 5 + level * 3;
        const minNum = 1;

        const types = ['add', 'subtract', 'multiply'];
        const type = types[Math.floor(Math.random() * types.length)];

        let a, b, answer;

        if (type === 'add') {
            a = Math.floor(Math.random() * maxNum) + minNum;
            b = Math.floor(Math.random() * maxNum) + minNum;
            answer = a + b;
            return {
                question: `${a} + ${b} = ?`,
                answer: answer,
                options: this.generateWrongOptions(answer, 3, maxNum * 2)
            };
        } else if (type === 'subtract') {
            a = Math.floor(Math.random() * maxNum) + minNum + 5;
            b = Math.floor(Math.random() * (a - minNum)) + minNum;
            answer = a - b;
            return {
                question: `${a} - ${b} = ?`,
                answer: answer,
                options: this.generateWrongOptions(answer, 3, maxNum * 2)
            };
        } else {
            a = Math.floor(Math.random() * (maxNum - 1)) + 2;
            b = Math.floor(Math.random() * (maxNum - 1)) + 2;
            answer = a * b;
            return {
                question: `${a} × ${b} = ?`,
                answer: answer,
                options: this.generateWrongOptions(answer, 3, maxNum * 2)
            };
        }
    }

    static generateWrongOptions(correct, count, maxVal) {
        const options = [correct];
        while (options.length < count + 1) {
            let wrong = Math.floor(Math.random() * maxVal) + 1;
            if (!options.includes(wrong)) {
                options.push(wrong);
            }
        }
        return options.sort(() => Math.random() - 0.5);
    }

    // Flashcard questions: hardcoded science/social studies bank
    static getFlashcardBank() {
        return [
            {
                question: "What is the capital of France?",
                options: ["Paris", "Lyon", "Marseille", "Nice"],
                correct: 0
            },
            {
                question: "Which planet is closest to the Sun?",
                options: ["Venus", "Mercury", "Earth", "Mars"],
                correct: 1
            },
            {
                question: "What is the chemical symbol for Gold?",
                options: ["Go", "Au", "Gd", "Ag"],
                correct: 1
            },
            {
                question: "Who wrote 'Romeo and Juliet'?",
                options: ["Christopher Marlowe", "William Shakespeare", "Ben Jonson", "John Webster"],
                correct: 1
            },
            {
                question: "What is the largest ocean on Earth?",
                options: ["Atlantic Ocean", "Indian Ocean", "Arctic Ocean", "Pacific Ocean"],
                correct: 3
            },
            {
                question: "How many continents are there?",
                options: ["5", "6", "7", "8"],
                correct: 2
            },
            {
                question: "What year did the Titanic sink?",
                options: ["1912", "1915", "1920", "1905"],
                correct: 0
            },
            {
                question: "Which element has the atomic number 1?",
                options: ["Helium", "Hydrogen", "Lithium", "Beryllium"],
                correct: 1
            },
            {
                question: "What is the smallest country in the world?",
                options: ["Monaco", "San Marino", "Vatican City", "Liechtenstein"],
                correct: 2
            },
            {
                question: "Which continent is the driest?",
                options: ["Asia", "Australia", "Antarctica", "Africa"],
                correct: 2
            },
            {
                question: "What is photosynthesis?",
                options: [
                    "Breaking down glucose",
                    "Process where plants convert light into chemical energy",
                    "Cellular respiration",
                    "Transport of water"
                ],
                correct: 1
            },
            {
                question: "Who was the first President of the United States?",
                options: ["Thomas Jefferson", "George Washington", "Benjamin Franklin", "John Adams"],
                correct: 1
            },
            {
                question: "What is the boiling point of water at sea level?",
                options: ["90°C", "100°C", "110°C", "120°C"],
                correct: 1
            },
            {
                question: "Which country has the most population?",
                options: ["India", "China", "United States", "Indonesia"],
                correct: 0
            },
            {
                question: "What is the Great Wall of China primarily made of?",
                options: ["Wood", "Brick and Stone", "Metal", "Concrete"],
                correct: 1
            },
            {
                question: "How many bones are in the adult human body?",
                options: ["186", "206", "226", "246"],
                correct: 1
            },
            {
                question: "What year did the Berlin Wall fall?",
                options: ["1987", "1988", "1989", "1990"],
                correct: 2
            },
            {
                question: "Which planet has the most moons?",
                options: ["Saturn", "Jupiter", "Uranus", "Neptune"],
                correct: 1
            },
            {
                question: "What is the primary gas in Earth's atmosphere?",
                options: ["Oxygen", "Nitrogen", "Carbon Dioxide", "Argon"],
                correct: 1
            },
            {
                question: "Which empire built Machu Picchu?",
                options: ["Aztec", "Maya", "Inca", "Olmec"],
                correct: 2
            },
            {
                question: "What is the speed of light?",
                options: [
                    "300,000 km/s",
                    "150,000 km/s",
                    "450,000 km/s",
                    "600,000 km/s"
                ],
                correct: 0
            },
            {
                question: "Which ocean is the shallowest?",
                options: ["Arctic Ocean", "Indian Ocean", "Atlantic Ocean", "Pacific Ocean"],
                correct: 0
            }
        ];
    }

    static getShuffledFlashcardBank() {
        const bank = this.getFlashcardBank();
        return bank.sort(() => Math.random() - 0.5);
    }
}
