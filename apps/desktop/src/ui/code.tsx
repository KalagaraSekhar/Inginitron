import { useEffect, useMemo, useState } from "react";
import { Check, Copy } from "lucide-react";
import { parseUnifiedDiff, toSplitRows, type DiffLine } from "../lib/diff";
import { highlight } from "../lib/highlight";
import { IconButton } from "./controls";

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const timer = setTimeout(() => setState("idle"), 1800);
    return () => clearTimeout(timer);
  }, [state]);
  const copy = () => navigator.clipboard.writeText(text).then(() => setState("copied"), () => setState("failed"));
  return <IconButton icon={state === "copied" ? Check : Copy} label={state === "copied" ? "Copied" : state === "failed" ? "Copy was blocked" : label} tip="left" onClick={() => void copy()} />;
}

const Code = ({ code, language }: { code: string; language: string }) => {
  const tokens = useMemo(() => highlight(code, language), [code, language]);
  return <>{tokens.map((token, index) => token.kind === "plain" ? token.text : <span key={index} className={`tok-${token.kind}`}>{token.text}</span>)}</>;
};

export function CodeBlock({ code, language }: { code: string; language: string }) {
  const isDiff = language === "diff" || language === "patch";
  return (
    <figure className="code-block">
      <figcaption><span>{language || "text"}</span><CopyButton text={code} label="Copy code" /></figcaption>
      <pre tabIndex={0}><code>{isDiff
        ? code.split("\n").map((line, index) => <span key={index} className={/^\+(?!\+\+)/.test(line) ? "diff-text add" : /^-(?!--)/.test(line) ? "diff-text remove" : "diff-text"}>{line || " "}</span>)
        : <Code code={code} language={language} />}</code></pre>
    </figure>
  );
}

const SIGN = { add: "+", remove: "−", context: " " } as const;
const LABEL = { add: "Added", remove: "Removed", context: undefined } as const;

export function DiffView({ diff, language, view }: { diff: string; language: string; view: "unified" | "split" }) {
  const parsed = useMemo(() => parseUnifiedDiff(diff), [diff]);
  if (!parsed.hunks.length) return <CodeBlock code={diff} language="diff" />;
  const half = (line: DiffLine | null, number: number | null, key: string) => (
    <>
      <td className="diff-number" key={`${key}n`}>{number}</td>
      <td className={`diff-code ${line?.kind ?? "blank"}`} key={key}>
        {line && <><i aria-label={LABEL[line.kind]}>{SIGN[line.kind]}</i><Code code={line.text} language={language} /></>}
      </td>
    </>
  );
  return (
    <div className="diff" tabIndex={0} role="region" aria-label="Proposed changes">
      <table className={`diff-${view}`}>
        {view === "split" && <colgroup><col className="diff-col-number" /><col /><col className="diff-col-number" /><col /></colgroup>}
        <thead className="sr-only"><tr>{view === "split" ? <><th>Old line</th><th>Before</th><th>New line</th><th>After</th></> : <><th>Old line</th><th>New line</th><th>Change</th></>}</tr></thead>
        {parsed.hunks.map((hunk, index) => (
          <tbody key={index}>
            <tr className="diff-hunk"><td colSpan={view === "split" ? 4 : 3}>{hunk.header}</td></tr>
            {view === "split"
              ? toSplitRows(hunk.lines).map((row, i) => <tr key={i}>{half(row.left, row.left?.oldNumber ?? null, "l")}{half(row.right, row.right?.newNumber ?? null, "r")}</tr>)
              : hunk.lines.map((line, i) => <tr key={i}><td className="diff-number">{line.oldNumber}</td>{half(line, line.newNumber, "u")}</tr>)}
          </tbody>
        ))}
      </table>
    </div>
  );
}

/** A whole file with line numbers. Selecting text copies code only. */
export function SourceView({ code, language }: { code: string; language: string }) {
  const lines = code.replace(/\n$/, "").split("\n").length;
  return (
    <div className="source" tabIndex={0} role="region" aria-label="Source code">
      <pre className="source-lines" aria-hidden="true">{Array.from({ length: lines }, (_, index) => index + 1).join("\n")}</pre>
      <pre><code><Code code={code} language={language} /></code></pre>
      <div className="source-copy"><CopyButton text={code} label="Copy source" /></div>
    </div>
  );
}
