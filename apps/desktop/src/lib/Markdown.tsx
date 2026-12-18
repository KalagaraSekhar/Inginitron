import { Fragment, memo, type ReactNode } from "react";
import { CodeBlock } from "../ui/code";
import { citedFile, useProjectFiles } from "./fileLinks";
import { href } from "./router";

// `__x__` is deliberately not bold: replies cite paths such as app/__init__.py.
/**
 * A small Markdown renderer for agent replies. It builds React elements only,
 * never HTML strings, so reply text cannot inject markup.
 */
const INLINE = /(`+)([\s\S]+?)\1|\*\*([^\s*][\s\S]*?)\*\*|(?<![\w*])\*([^\s*][^*\n]*?)\*(?![\w*])|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;

function InlineCode({ text }: { text: string }) {
  const path = citedFile(text, useProjectFiles());
  return path ? <a className="cited" href={href("files", path)} title="Open in the explorer"><code>{text}</code></a> : <code>{text}</code>;
}

function inline(text: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    if (match.index > last) nodes.push(text.slice(last, match.index));
    const key = match.index;
    if (match[2] !== undefined) nodes.push(<InlineCode key={key} text={match[2]} />);
    else if (match[3] !== undefined) nodes.push(<strong key={key}>{inline(match[3])}</strong>);
    else if (match[4] !== undefined) nodes.push(<em key={key}>{inline(match[4])}</em>);
    else nodes.push(<a key={key} href={match[6]} target="_blank" rel="noreferrer noopener">{match[5]}</a>);
    last = match.index + match[0].length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

const FENCE = /^\s*(`{3,}|~{3,})\s*([\w+#.-]*)[^`]*$/;
const HEADING = /^(#{1,6})\s+(.*?)\s*#*$/;
const ITEM = /^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/;
const RULE = /^\s*([-*_])(?:\s*\1){2,}\s*$/;
const TABLE_RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

const cells = (row: string) =>
  row.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((cell) => cell.replace(/\\\|/g, "|").trim());

type ListItem = { text: string[]; nested: string[] };

function renderList(lines: string[], key: number): ReactNode {
  const first = ITEM.exec(lines[0])!;
  const indent = first[1].length;
  const items: ListItem[] = [];
  for (const line of lines) {
    const match = ITEM.exec(line);
    if (match && match[1].length <= indent) items.push({ text: [match[3]], nested: [] });
    else if (match || items.at(-1)!.nested.length) items.at(-1)!.nested.push(line);
    else items.at(-1)!.text.push(line.trim());
  }
  const body = items.map((item, index) => (
    <li key={index}>{inline(item.text.join(" "))}{item.nested.length > 0 && renderBlocks(dedent(item.nested))}</li>
  ));
  return /\d/.test(first[2])
    ? <ol key={key} start={Number.parseInt(first[2], 10)}>{body}</ol>
    : <ul key={key}>{body}</ul>;
}

function dedent(lines: string[]): string[] {
  const indents = lines.filter((line) => line.trim()).map((line) => line.length - line.trimStart().length);
  const depth = indents.length ? Math.min(...indents) : 0;
  return lines.map((line) => line.slice(depth));
}

function renderBlocks(lines: string[]): ReactNode[] {
  const blocks: ReactNode[] = [];
  let index = 0;
  const startsBlock = (line: string) =>
    FENCE.test(line) || HEADING.test(line) || ITEM.test(line) || RULE.test(line) || line.trimStart().startsWith(">");

  while (index < lines.length) {
    const line = lines[index];
    const key = index;
    if (!line.trim()) { index++; continue; }

    const fence = FENCE.exec(line);
    if (fence) {
      const body: string[] = [];
      index++;
      while (index < lines.length && !lines[index].trim().startsWith(fence[1])) body.push(lines[index++]);
      index++;
      blocks.push(<CodeBlock key={key} code={body.join("\n")} language={fence[2]} />);
      continue;
    }
    // Patch previews from the agent arrive as bare unified diffs.
    if (/^--- a\//.test(line) && /^\+\+\+ b\//.test(lines[index + 1] ?? "")) {
      const body: string[] = [];
      while (index < lines.length && (/^(---|\+\+\+|@@|[ +\-\\])/.test(lines[index]) || lines[index] === "")) body.push(lines[index++]);
      blocks.push(<CodeBlock key={key} code={body.join("\n").trimEnd()} language="diff" />);
      continue;
    }
    const heading = HEADING.exec(line);
    if (heading) {
      blocks.push(<p key={key} role="heading" aria-level={Math.min(6, heading[1].length + 2)} className={`md-h md-h${Math.min(3, heading[1].length)}`}>{inline(heading[2])}</p>);
      index++;
      continue;
    }
    if (RULE.test(line)) { blocks.push(<hr key={key} />); index++; continue; }
    if (line.includes("|") && TABLE_RULE.test(lines[index + 1] ?? "")) {
      const head = cells(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) rows.push(cells(lines[index++]));
      blocks.push(
        <div className="table-scroll" key={key}>
          <table className="table">
            <thead><tr>{head.map((cell, i) => <th key={i}>{inline(cell)}</th>)}</tr></thead>
            <tbody>{rows.map((row, r) => <tr key={r}>{head.map((_, i) => <td key={i}>{inline(row[i] ?? "")}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (line.trimStart().startsWith(">")) {
      const body: string[] = [];
      while (index < lines.length && lines[index].trimStart().startsWith(">")) body.push(lines[index++].replace(/^\s*>\s?/, ""));
      blocks.push(<blockquote key={key}>{renderBlocks(body)}</blockquote>);
      continue;
    }
    if (ITEM.test(line)) {
      const body: string[] = [];
      while (index < lines.length && (ITEM.test(lines[index]) || /^\s+\S/.test(lines[index]) ||
        (!lines[index].trim() && ITEM.test(lines[index + 1] ?? "")))) {
        if (lines[index].trim()) body.push(lines[index]);
        index++;
      }
      blocks.push(renderList(body, key));
      continue;
    }
    const body = [line];
    index++;
    while (index < lines.length && lines[index].trim() && !startsBlock(lines[index])) body.push(lines[index++]);
    blocks.push(<p key={key}>{body.map((text, i) => <Fragment key={i}>{i > 0 && <br />}{inline(text)}</Fragment>)}</p>);
  }
  return blocks;
}

export const Markdown = memo(function Markdown({ text }: { text: string }) {
  return <div className="md">{renderBlocks(text.replace(/\r\n/g, "\n").split("\n"))}</div>;
});
