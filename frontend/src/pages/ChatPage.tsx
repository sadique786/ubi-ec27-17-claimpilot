import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, askQuestion, isUnauthenticated } from "../api/client";
import {
  COVER_TYPES,
  DOCUMENTS,
  type ChatAnswer,
  type ChatQuestion,
  type Citation,
  type CoverType,
  type DocumentId,
} from "../api/types";
import { SESSION_ENDED } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { ClauseText } from "../components/ClauseText";
import { COVER_LABELS, humanize } from "../format";

// The three questions that the assignment names.
const EXAMPLES = [
  "Is windscreen damage covered under third party only?",
  "What excess applies to young drivers?",
  "What evidence is needed for a theft claim?",
];

type Reply =
  | { kind: "waiting" }
  | { kind: "failed"; error: ApiError }
  | { kind: "answered"; answer: ChatAnswer };

interface Exchange {
  id: number;
  asked: ChatQuestion;
  reply: Reply;
}

export function ChatPage() {
  const { session, logout } = useAuth();
  const [question, setQuestion] = useState("");
  const [coverType, setCoverType] = useState<CoverType | null>(null);
  const [document, setDocument] = useState<DocumentId | null>(null);
  const [exchanges, setExchanges] = useState<Exchange[]>([]); // newest first
  const waiting = exchanges.some((exchange) => exchange.reply.kind === "waiting");

  // After the user leaves the page, a late answer must not sign them out or change anything.
  const onScreen = useRef(true);
  useEffect(() => {
    onScreen.current = true;
    return () => {
      onScreen.current = false;
    };
  }, []);

  // `id` is the exchange to fill in: a new one, or a failed one that is tried again.
  async function ask(asked: ChatQuestion, id: number) {
    const show = (reply: Reply) =>
      setExchanges((list) => [
        ...(list.some((e) => e.id === id) ? [] : [{ id, asked, reply }]),
        ...list.map((e) => (e.id === id ? { ...e, reply } : e)),
      ]);
    show({ kind: "waiting" });
    try {
      const answer = await askQuestion(session?.token ?? "", asked);
      if (onScreen.current) show({ kind: "answered", answer });
    } catch (err) {
      if (!onScreen.current) return;
      if (isUnauthenticated(err)) {
        logout(SESSION_ENDED);
        return;
      }
      const error =
        err instanceof ApiError
          ? err
          : new ApiError(0, "UNKNOWN_ERROR", "The server's answer could not be read.", null);
      show({ kind: "failed", error });
    }
  }

  function askNew(text: string) {
    void ask({ question: text, cover_type: coverType, document }, exchanges.length + 1);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (question.trim() === "") return;
    askNew(question.trim());
    setQuestion("");
  }

  return (
    <>
      <title>Wording chat | ClaimPilot</title>
      <h1>Wording chat</h1>
      <p>
        Answers come from the policy wording and the claims manual. They do not decide a claim.
        Each question stands alone.
      </p>

      <form className="panel chat-form" onSubmit={handleSubmit}>
        <label>
          Your question
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            required
            maxLength={500}
            rows={2}
          />
        </label>
        <div className="chat-options">
          <label>
            Cover type
            <select
              value={coverType ?? ""}
              onChange={(e) => setCoverType((e.target.value || null) as CoverType | null)}
            >
              <option value="">Any cover type</option>
              {COVER_TYPES.map((value) => (
                <option key={value} value={value}>
                  {COVER_LABELS[value]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Document
            <select
              value={document ?? ""}
              onChange={(e) => setDocument((e.target.value || null) as DocumentId | null)}
            >
              <option value="">Both documents</option>
              {DOCUMENTS.map((value) => (
                <option key={value} value={value}>
                  {humanize(value)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={waiting}>
            Ask
          </button>
        </div>
        <div role="group" aria-label="Example questions" className="examples-list">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              className="secondary"
              disabled={waiting}
              onClick={() => askNew(example)}
            >
              {example}
            </button>
          ))}
        </div>
      </form>

      <ol className="exchanges" aria-label="Questions and answers">
        {exchanges.map((exchange) => (
          <li key={exchange.id} className="panel">
            <h2>{exchange.asked.question}</h2>
            <Filters asked={exchange.asked} />
            <ReplyView
              reply={exchange.reply}
              canRetry={!waiting}
              onRetry={() => void ask(exchange.asked, exchange.id)}
            />
          </li>
        ))}
      </ol>
    </>
  );
}

function Filters({ asked }: { asked: ChatQuestion }) {
  const used = [
    asked.cover_type && COVER_LABELS[asked.cover_type],
    asked.document && humanize(asked.document),
  ].filter(Boolean);
  return used.length > 0 ? <p className="small">Searched only: {used.join(", ")}</p> : null;
}

function ReplyView({
  reply,
  canRetry,
  onRetry,
}: {
  reply: Reply;
  canRetry: boolean;
  onRetry: () => void;
}) {
  if (reply.kind === "waiting") {
    return (
      <div role="status">
        <p>Searching the documents… This can take up to 90 seconds.</p>
      </div>
    );
  }
  if (reply.kind === "failed") {
    return (
      <div role="alert" className="error">
        <p>{reply.error.message}</p>
        {reply.error.requestId && <p className="small">Request ID: {reply.error.requestId}</p>}
        <button type="button" disabled={!canRetry} onClick={onRetry}>
          Try again
        </button>
      </div>
    );
  }
  const { answer } = reply;
  // The same status element as while waiting, so that a screen reader announces the answer.
  return (
    <div role="status">
      <p className={answer.answerable ? "free-text" : "notice"}>{answer.answer}</p>
      {answer.answerable && (
        <>
          <h3>Sources</h3>
          {answer.citations.map((citation) => (
            <Source key={citation.clause_id} citation={citation} />
          ))}
        </>
      )}
    </div>
  );
}

// The clause text comes from the database, so the user can check the answer against it.
function Source({ citation }: { citation: Citation }) {
  return (
    <details>
      <summary>
        <strong>{citation.clause_id}</strong> {citation.title}
      </summary>
      <p className="small">
        {citation.document}, {citation.section}
      </p>
      <ClauseText text={citation.text} />
    </details>
  );
}
