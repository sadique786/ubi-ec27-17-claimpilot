# Guide for the 20 final questions (AC-12)

Sadique Ul Hussain writes 20 questions that test document search and its answers. The questions are the independent test: Claude wrote the 40 tuning questions, so somebody else has to write these.

## Order

1. Write the 20 questions from the two documents only, before seeing any answer from the system.
2. Do not open `ai/eval/tuning_questions.toml` until your questions are committed. Similar subjects are fine; a test finds identical questions.
3. Commit the questions before the final run. They are never used to choose a model, a limit or a prompt.

## What to use

| File | Use |
|---|---|
| `corpus/motor_policy_wording.md`, `corpus/claims_handling_manual.md` | The only sources for your questions |
| `ai/eval/final_questions.toml` | Your answers go here. The 20 entries are already in place |

## How to fill in an entry

| Field | What to write |
|---|---|
| `id`, `answerable` | Already filled in. Leave them as they are |
| `text` | The question, as a claims handler would ask it. At most 500 characters |
| `expected_clauses` | The clause that answers the question. Add a second one only if it answers the question by itself too |
| `key_facts` | One to three short facts that a correct answer must contain |

A made-up example, about a clause that does not exist:

```toml
[[question]]
id = "F00"
text = "Do we pay for a bicycle on the roof rack?"
answerable = true
expected_clauses = ["PW-Z.1"]
key_facts = ["Yes, up to £50"]
```

- Put every text in double quotes. If you need a double quote inside a text, write `\"`.
- **F01 to F16:** questions that the documents answer. Include the three from the assignment: windscreen damage under third party only, the excess for young drivers, and the evidence for theft claims. Use both documents and different parts of them.
- **F17 to F20:** questions that the documents do not answer. Leave both lists empty. At least three should sound like real insurance questions, because those are the hard ones to refuse. Search both files for the main word first, to be sure that the answer is not there.

## Before you commit

```bash
uv run pytest tests/acceptance/test_question_files.py
```

The check finds form mistakes only, such as a clause ID that does not exist. It never judges a question. The sheet must be either untouched or complete, so a half-filled sheet fails.

## The final run

One run, after your questions are merged and every setting is frozen. It takes about 15 minutes on the Mac, and then 20 to 30 minutes of marking.

1. Get the merged version and start it. Ollama must be running with both models.

   ```bash
   git switch main && git pull
   docker compose -f infra/compose.yaml up --build -d
   docker compose -f infra/compose.yaml ps -a
   ```

   `corpus` must show `Exited (0)`. If it does not, see the [runbook](../runbook/docker_compose.md).

2. Send the 20 questions. The script signs in and uses the real `POST /chat`.

   ```bash
   export RAG_EVAL_PASSWORD="$(grep '^SEED_HANDLER_PASSWORD=' .env.migrate | cut -d= -f2-)"
   uv run python -m ai.eval.rag_evaluation ask \
       --out docs/evidence/ac12/run-1 --machine "MacBook Air M4, 16 GB"
   ```

3. Open `docs/evidence/ac12/run-1/marks.toml`. For each answer, write `correct` or `wrong` between the quotes. An answer is correct when it says every key fact and nothing that the documents contradict. Refusals and errors are counted by the script, so they are not in the list.

4. Make the report, then commit the whole folder.

   ```bash
   uv run python -m ai.eval.rag_evaluation report docs/evidence/ac12/run-1
   ```

The first result stays in the repository, whatever it is. If something is fixed afterwards, the next run goes in `run-2` and is called a repeat on known questions.

| Measure | Pass mark |
|---|---|
| Unanswerable questions refused | 4 of 4 |
| An expected clause among the eight retrieved | 15 of 16 |
| Answer correct, marked by you | 14 of 16 |
| Shown answers with only valid citations | all |
