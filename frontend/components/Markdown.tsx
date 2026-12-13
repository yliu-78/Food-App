// Renders markdown written by the LLM or the user. react-markdown builds React
// elements and ignores raw HTML, so model output can't inject scripts (HANDOFF §8).
import ReactMarkdown from "react-markdown";

export default function Markdown({ children }: { children: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown>{children}</ReactMarkdown>
    </div>
  );
}
