// Run: bun test ./pi/answers.test.ts
import { expect, test } from "bun:test";
import { answersOf } from "./answers.ts";

const DECISION = "**DECISION NEEDED:** may I push to `main`?\n1. Push to main (default)\n2. Leave it\n";

test("the buttons are the answers to the decision, not a list that comes after it", () => {
	expect(answersOf(`${DECISION}\nNext I could:\n\n1. Show the diff\n2. Run the tests\n`).map((a) => a.text)).toEqual(["Option 1: Push to main (default)", "Option 2: Leave it"]);
	expect(answersOf(`Done:\n1. one\n2. two\n\n${DECISION}`).map((a) => a.label)).toEqual(["Push to main (default)", "Leave it"]);
});
