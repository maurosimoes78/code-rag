import { Prism } from "prism-react-renderer";

// prism-react-renderer bundles a subset of grammars; extra Prism components
// register themselves on the global Prism instance, so expose it first.
(globalThis as unknown as { Prism: typeof Prism }).Prism = Prism;

export { Prism };
