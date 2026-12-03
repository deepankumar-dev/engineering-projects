import { greet } from "@/services/greeter";
import { formatName } from "@utils";

function main() {
  console.log(greet(formatName("world")));
}

main();
