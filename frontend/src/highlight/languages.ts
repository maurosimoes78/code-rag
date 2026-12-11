import "./prism";
import "prismjs/components/prism-java";

/** Maps the backend's language names to Prism grammar names. */
const PRISM_LANGUAGES: Record<string, string> = {
  python: "python",
  javascript: "javascript",
  typescript: "typescript",
  cpp: "cpp",
  go: "go",
  java: "java",
};

export function prismLanguage(language: string): string {
  return PRISM_LANGUAGES[language] ?? "clike";
}
