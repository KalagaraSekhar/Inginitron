type Part = { text: string; files: string[]; attachments: { name: string; text: string }[] };

/** The chat endpoint accepts one text field, so context travels inside the message. */
export function composeMessage({ text, files, attachments }: Part, instructions: string): string {
  const sections = [text.trim()];
  if (files.length) sections.push(`Read these project files first:\n${files.map((path) => `- \`${path}\``).join("\n")}`);
  for (const file of attachments) {
    const longest = Math.max(2, ...[...file.text.matchAll(/`{3,}/g)].map((match) => match[0].length));
    const fence = "`".repeat(longest + 1);
    const language = /\.([a-z0-9]+)$/i.exec(file.name)?.[1] ?? "";
    sections.push(`Attached file \`${file.name}\`:\n${fence}${language}\n${file.text.trimEnd()}\n${fence}`);
  }
  if (instructions.trim()) sections.push(`Project instructions:\n${instructions.trim()}`);
  return sections.filter(Boolean).join("\n\n");
}

/** Finds the first unified diff in a reply, for handing over to patch review. */
export function findDiffTarget(reply: string): string | null {
  return /^--- a\/(\S+)/m.exec(reply)?.[1] ?? null;
}
