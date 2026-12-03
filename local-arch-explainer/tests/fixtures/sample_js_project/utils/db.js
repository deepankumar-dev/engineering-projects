function connectDb() {
  console.log("connecting");
}

const disconnect = () => {
  console.log("disconnecting");
};

module.exports = { connectDb, disconnect };
