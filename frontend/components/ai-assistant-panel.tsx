'use client';

import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Bot, FileCode2, RotateCcw, Send, Sparkles } from 'lucide-react';
import type { AskResponse, GraphNodeData } from '@/lib/types';

interface AiAssistantPanelProps {
  messages: AskResponse[];
  loading: boolean;
  error: string | null;
  isSample: boolean;
  focusedNode: GraphNodeData | null;
  onAsk: (question: string) => Promise<void>;
  onClear: () => void;
  onSelectNodeById: (nodeId: string) => void;
}

const STARTER_PROMPTS = [
  'Give an architectural overview of this repository',
  'What happens when login or the main entry point runs?',
  'Which tests cover the core functions?',
];

function renderFormattedText(text: string) {
  // Split inline `code` segments safely into styled <code> elements
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code key={idx} className="mono rounded bg-white/[.08] px-1.5 py-0.5 text-[11px] text-teal-200">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export default function AiAssistantPanel({
  messages,
  loading,
  error,
  isSample,
  focusedNode,
  onAsk,
  onClear,
  onSelectNodeById,
}: AiAssistantPanelProps) {
  const [question, setQuestion] = useState('');
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, loading]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;
    setQuestion('');
    await onAsk(trimmed);
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="border-b border-white/[.06] px-4 py-3.5 sm:px-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <Bot size={15} className="text-teal-300" aria-hidden="true" />
            GraphRAG assistant
          </h2>
          <div className="flex items-center gap-1.5">
            {messages.length > 0 && (
              <button
                type="button"
                onClick={onClear}
                title="Clear chat"
                className="flex items-center gap-1 rounded-md border border-white/10 px-2 py-0.5 text-[10px] text-slate-300 hover:bg-white/[.06]"
              >
                <RotateCcw size={10} aria-hidden="true" />
                Reset
              </button>
            )}
            <span className="mono whitespace-nowrap rounded-full border border-white/10 bg-white/[.04] px-2 py-0.5 text-[10px] text-slate-300">
              {isSample ? 'Demo mode' : 'Citation grounded'}
            </span>
          </div>
        </div>
        <p className="mt-1 text-[11px] text-slate-400">
          Retrieves graph neighborhoods and source snippets with clickable citations.
        </p>
        {focusedNode && (
          <div className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-teal-300/25 bg-teal-300/10 px-2 py-0.5 text-[10px] text-teal-200">
            <span>Focus:</span>
            <code className="mono font-semibold">{focusedNode.name}</code>
          </div>
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-3 overflow-y-auto p-4 sm:p-5">
        {messages.length === 0 ? (
          <div className="space-y-3">
            <p className="text-xs text-slate-400">
              Pick a starter question or ask about any symbol, call path, or test:
            </p>
            <div className="space-y-2">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onAsk(prompt)}
                  disabled={loading}
                  className="flex w-full items-center gap-2 rounded-xl border border-white/[.08] bg-white/[.025] px-3 py-2.5 text-left text-xs text-slate-200 transition hover:border-teal-300/35 hover:bg-white/[.05] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                >
                  <Sparkles size={13} className="shrink-0 text-teal-300" aria-hidden="true" />
                  <span>{prompt}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div key={msg.id} className="space-y-2.5 rounded-2xl border border-white/[.08] bg-white/[.025] p-4">
              <div className="text-xs font-semibold text-teal-200">Q: {msg.question}</div>
              <div className="whitespace-pre-wrap text-xs leading-relaxed text-slate-200">
                {renderFormattedText(msg.answer)}
              </div>

              {msg.citations.length > 0 && (
                <div className="pt-1">
                  <div className="mono mb-1.5 text-[9px] uppercase tracking-widest text-slate-400">
                    Evidence citations
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {msg.citations.map((cite, idx) => (
                      <button
                        key={`${cite.node_id}-${idx}`}
                        type="button"
                        onClick={() => onSelectNodeById(cite.node_id)}
                        className="mono inline-flex items-center gap-1 rounded-md border border-teal-300/25 bg-teal-300/10 px-2 py-1 text-[10px] text-teal-100 transition hover:bg-teal-300/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                      >
                        <FileCode2 size={11} aria-hidden="true" />
                        {cite.file_path}:{cite.start_line}–{cite.end_line}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {msg.graph_paths.length > 0 && (
                <details className="pt-1">
                  <summary className="cursor-pointer text-[10px] font-medium text-slate-400 hover:text-slate-200">
                    Retrieved graph paths ({msg.graph_paths.length})
                  </summary>
                  <ul className="mono mt-2 space-y-1.5 overflow-x-auto rounded-lg bg-black/30 p-2.5 text-[10px] text-slate-300">
                    {msg.graph_paths.map((gp, i) => (
                      <li key={i} className="break-words leading-relaxed">
                        {gp}
                      </li>
                    ))}
                  </ul>
                </details>
              )}

              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-white/[.05] pt-2 text-[10px] text-slate-400">
                <span className="mono whitespace-nowrap">Mode: {msg.mode}</span>
                {msg.limitations[0] && <span className="text-slate-500">{msg.limitations[0]}</span>}
              </div>
            </div>
          ))
        )}

        {loading && (
          <div className="rounded-xl border border-white/[.08] bg-white/[.03] p-3 text-xs text-slate-300" aria-busy="true">
            Retrieving graph neighborhood and validating citations…
          </div>
        )}

        {error && (
          <div role="alert" className="rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-xs text-rose-200">
            {error}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form onSubmit={handleSubmit} className="border-t border-white/[.06] p-3.5 sm:p-4">
        <label htmlFor="ai-question-input" className="sr-only">
          Ask a question about this repository
        </label>
        <div className="flex gap-2">
          <input
            id="ai-question-input"
            name="question"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about symbols, call paths, or tests…"
            className="min-w-0 flex-1 rounded-xl border border-white/15 bg-black/30 px-3 py-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
          />
          <button
            type="submit"
            disabled={loading || question.trim().length < 2}
            aria-label="Send question"
            className="flex items-center justify-center rounded-xl bg-teal-300 px-3.5 py-2.5 text-slate-950 transition hover:bg-teal-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 disabled:opacity-40"
          >
            <Send size={14} aria-hidden="true" />
          </button>
        </div>
      </form>
    </div>
  );
}
