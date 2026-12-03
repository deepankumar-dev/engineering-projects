const express = require("express");
const userRoutes = require("./routes/users");
const { connectDb } = require("./utils/db");

const app = express();
app.use("/users", userRoutes);
connectDb();

app.listen(3000, () => {
  console.log("listening");
});
