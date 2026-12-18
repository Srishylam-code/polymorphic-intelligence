import React, { useState } from "react";

function renderInline(text) {
  const parts = [];
  const tokenRegex = /(`[^`]+`|\*\*[^*]+\*\*|_[^_]+_)/g;
  let lastIdx = 0;
  let match;
  let key = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      parts.push(text.slice(lastIdx, match.index));
    }
    const tok = match[0];
    if (tok.startsWith("`")) {
      parts.push(
        <code key={key++} className="md-inline-code">
          {tok.slice(1, -1)}
        </code>
      );
    } else if (tok.startsWith("**")) {
      parts.push(<strong key={key++}>{tok.slice(2, -2)}</strong>);
    } else if (tok.startsWith("_")) {
      parts.push(<em key={key++}>{tok.slice(1, -1)}</em>);
    }
    lastIdx = tokenRegex.lastIndex;
  }
  if (lastIdx < text.length) {
    parts.push(text.slice(lastIdx));
  }
  return parts;
}

function CodeBlock({ lang, code }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = (e) => {
    e.stopPropagation();
    navigator.clipboard?.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="md-code-block" onClick={(e) => e.stopPropagation()}>
      <div className="md-code-head">
        <span>{lang || "code"}</span>
        <button type="button" onClick={handleCopy} className="md-copy-btn">
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="md-code-pre">
        <code>{code}</code>
      </pre>
    </div>
  );
}

export default function MarkdownRenderer({ content }) {
  if (!content) return null;

  const segments = [];
  const fenceRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;

  while ((match = fenceRegex.exec(content)) !== null) {
    if (match.index > lastIndex) {
      segments.push({ type: "text", value: content.slice(lastIndex, match.index) });
    }
    segments.push({ type: "code", lang: match[1], value: match[2].replace(/\n$/, "") });
    lastIndex = fenceRegex.lastIndex;
  }
  if (lastIndex < content.length) {
    segments.push({ type: "text", value: content.slice(lastIndex) });
  }

  return (
    <div className="md-root">
      {segments.map((seg, idx) => {
        if (seg.type === "code") {
          return <CodeBlock key={idx} lang={seg.lang} code={seg.value} />;
        }

        const lines = seg.value.split("\n");
        return lines.map((line, lineIdx) => {
          const trimmed = line.trim();
          if (!trimmed) return null;

          if (trimmed.startsWith("#### ")) {
            return <h4 key={`${idx}-${lineIdx}`}>{renderInline(trimmed.slice(5))}</h4>;
          }
          if (trimmed.startsWith("### ")) {
            return <h3 key={`${idx}-${lineIdx}`}>{renderInline(trimmed.slice(4))}</h3>;
          }
          if (trimmed.startsWith("## ")) {
            return <h2 key={`${idx}-${lineIdx}`}>{renderInline(trimmed.slice(3))}</h2>;
          }
          if (/^[-*]\s+/.test(trimmed)) {
            return (
              <div key={`${idx}-${lineIdx}`} className="md-list-item">
                <span className="md-bullet" aria-hidden="true" />
                <span>{renderInline(trimmed.replace(/^[-*]\s+/, ""))}</span>
              </div>
            );
          }
          if (/^\d+\.\s+/.test(trimmed)) {
            const num = trimmed.match(/^(\d+\.)\s+/)?.[1];
            return (
              <div key={`${idx}-${lineIdx}`} className="md-list-item">
                <span className="md-num">{num}</span>
                <span>{renderInline(trimmed.replace(/^\d+\.\s+/, ""))}</span>
              </div>
            );
          }
          return <p key={`${idx}-${lineIdx}`}>{renderInline(line)}</p>;
        });
      })}
    </div>
  );
}
