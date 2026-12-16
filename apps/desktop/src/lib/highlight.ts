export type Token = { kind: "plain" | "comment" | "string" | "keyword" | "number" | "call"; text: string };

const KEYWORDS: Record<string, string> = {
  python: "and as assert async await break class continue def del elif else except False finally for from global if import in is lambda match None nonlocal not or pass raise return True try while with yield case self",
  script: "abstract as async await boolean break case catch class const continue default delete do else enum export extends false finally for from function if implements import in instanceof interface let new null number of private protected public readonly return static string super switch this throw true try type typeof undefined var void while yield",
  java: "abstract boolean break byte case catch char class const continue default do double else enum extends false final finally float for if implements import instanceof int interface long new null package private protected public record return short static super switch this throw throws true try var void volatile while",
  sql: "select from where insert into values update set delete create table alter drop index join left right inner outer on as and or not null primary key foreign references group by order having limit offset union distinct case when then else end",
  shell: "if then else elif fi for in do done while case esac function return export local echo cd set exit",
  rust: "as async await break const continue crate else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while",
  go: "break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var nil true false",
  data: "true false null",
};
const ALIASES: Record<string, string> = {
  py: "python", python: "python", js: "script", jsx: "script", ts: "script", tsx: "script", javascript: "script", typescript: "script",
  java: "java", kotlin: "java", kt: "java", c: "java", cpp: "java", cs: "java", sql: "sql", sh: "shell", bash: "shell", shell: "shell",
  rs: "rust", rust: "rust", go: "go", json: "data", yaml: "data", yml: "data", toml: "data",
};
const HASH_COMMENTS = new Set(["python", "shell", "data"]);

const PATTERNS = new Map<string, RegExp>();
function patternFor(language: string): RegExp {
  let pattern = PATTERNS.get(language);
  if (!pattern) {
    const comment = HASH_COMMENTS.has(language) ? "#[^\\n]*" : language === "sql" ? "--[^\\n]*" : "\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?\\*\\/";
    const string = `${language === "python" ? "\"\"\"[\\s\\S]*?\"\"\"|'''[\\s\\S]*?'''|" : ""}"(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*'|\`(?:\\\\.|[^\`\\\\])*\``;
    pattern = new RegExp(`(${comment})|(${string})|\\b(\\d[\\d_.]*)\\b|([A-Za-z_$][\\w$]*)(?=(\\s*\\()?)`, "g");
    PATTERNS.set(language, pattern);
  }
  return pattern;
}

/** A small lexer for readable code blocks. It is display-only, not a parser. */
export function highlight(code: string, hint: string): Token[] {
  const language = ALIASES[hint.toLowerCase()];
  if (!language || code.length > 60_000) return [{ kind: "plain", text: code }];
  const words = new Set(KEYWORDS[language].split(" "));
  const tokens: Token[] = [];
  let last = 0;
  const push = (kind: Token["kind"], text: string) => {
    const previous = tokens.at(-1);
    if (previous && previous.kind === kind && kind === "plain") previous.text += text;
    else if (text) tokens.push({ kind, text });
  };
  for (const match of code.matchAll(patternFor(language))) {
    push("plain", code.slice(last, match.index));
    const [text, comment, string, number, word, call] = match;
    if (comment !== undefined) push("comment", text);
    else if (string !== undefined) push("string", text);
    else if (number !== undefined) push("number", text);
    else if (words.has(language === "sql" ? word.toLowerCase() : word)) push("keyword", text);
    else push(call !== undefined ? "call" : "plain", text);
    last = match.index + text.length;
  }
  push("plain", code.slice(last));
  return tokens;
}
