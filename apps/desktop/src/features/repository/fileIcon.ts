import { Braces, Database, File, FileCode2, FileCog, FileImage, FileLock2, FileTerminal, FileText, FlaskConical, type LucideIcon } from "lucide-react";
import { extensionOf } from "../../lib/format";

const BY_EXTENSION: Record<string, LucideIcon> = {
  json: Braces, yaml: FileCog, yml: FileCog, toml: FileCog, ini: FileCog, cfg: FileCog, md: FileText, txt: FileText, rst: FileText, log: FileText,
  png: FileImage, jpg: FileImage, jpeg: FileImage, svg: FileImage, gif: FileImage, ico: FileImage, webp: FileImage,
  sql: Database, db: Database, csv: Database, sh: FileTerminal, ps1: FileTerminal, bat: FileTerminal, lock: FileLock2,
};
const CODE = /^(py|tsx?|jsx?|mjs|java|kt|go|rs|rb|php|cs|c|h|cpp|hpp|swift|dart|html|css|scss|vue|svelte)$/;

export function fileIcon(name: string): LucideIcon {
  if (/(^test_|_test\.|\.test\.|\.spec\.)/.test(name)) return FlaskConical;
  const extension = extensionOf(name);
  return BY_EXTENSION[extension] ?? (CODE.test(extension) ? FileCode2 : File);
}
