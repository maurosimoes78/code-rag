import { Highlight, themes } from "prism-react-renderer";

import { prismLanguage } from "../highlight/languages";
import { Prism } from "../highlight/prism";

interface CodeBlockProps {
  code: string;
  language: string;
  firstLine: number;
}

/** Syntax-highlighted code with line numbers matching the source file. */
export function CodeBlock({ code, language, firstLine }: CodeBlockProps) {
  return (
    <Highlight prism={Prism} code={code} language={prismLanguage(language)} theme={themes.vsDark}>
      {({ className, style, tokens, getLineProps, getTokenProps }) => (
        <pre className={`code ${className}`} style={style} data-testid="code-block">
          {tokens.map((line, index) => (
            <div key={index} {...getLineProps({ line })}>
              <span className="line-number">{firstLine + index}</span>
              {line.map((token, key) => (
                <span key={key} {...getTokenProps({ token })} />
              ))}
            </div>
          ))}
        </pre>
      )}
    </Highlight>
  );
}
