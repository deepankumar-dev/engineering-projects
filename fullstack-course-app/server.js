const express = require("express");
const fs = require("fs");
const path = require("path");

const app = express();
const PORT = 3000;
const PROGRESS_FILE = path.join(__dirname, "progress.json");

app.use(express.json());
app.use(express.static(path.join(__dirname, "public")));

app.get("/api/progress", (req, res) => {
  if (!fs.existsSync(PROGRESS_FILE)) {
    return res.json({ completed: {}, quizAnswers: {}, streak: 0, lastVisit: null });
  }
  const data = fs.readFileSync(PROGRESS_FILE, "utf-8");
  res.json(JSON.parse(data));
});

app.post("/api/progress", (req, res) => {
  fs.writeFileSync(PROGRESS_FILE, JSON.stringify(req.body, null, 2));
  res.status(200).json({ ok: true });
});

app.listen(PORT, () => {
  console.log(`Full-Stack Foundations running at http://localhost:${PORT}`);
});
