import { useEffect, useRef, useState } from 'react';
import { Send, Mic, MicOff, RotateCcw, Sparkles, User, Loader2 } from 'lucide-react';
import ToolTrace from './ToolTrace';

function renderInlineFormatting(text) {
  // Lightweight safe renderer for **bold** and `code` spans
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={idx}
          className="px-1 py-0.5 rounded bg-slate-800 text-orange-300 font-mono text-[12px]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export default function ChatPanel({
  user,
  messages,
  streaming,
  onSend,
  onReset,
}) {
  const [input, setInput] = useState('');
  const [listening, setListening] = useState(false);
  const bottomRef = useRef(null);
  const recognitionRef = useRef(null);

  const speechSupported =
    typeof window !== 'undefined' &&
    Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streaming]);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.stop();
      } catch {
        // Ignore cleanup errors from SpeechRecognition
      }
    };
  }, []);

  const starterPrompts = [
    `Order something spicy under ₹300 that arrives in 30 mins`,
    user.diet === 'jain' ? 'Get me a light jain lunch' : 'Recommend a top-rated dinner under ₹350',
    user.allergens?.length
      ? `What can I safely eat without ${user.allergens[0]}?`
      : 'Order 10 paneer dishes for the office',
    'Something nice',
  ];

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || streaming) return;
    setInput('');
    onSend(trimmed);
  };

  const toggleVoice = () => {
    if (!speechSupported) return;
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const rec = new SpeechRec();
    rec.lang = 'en-IN';
    rec.interimResults = false;
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || '';
      if (transcript) {
        setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
      }
    };
    recognitionRef.current = rec;
    try {
      rec.start();
    } catch {
      setListening(false);
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl flex flex-col h-[calc(100vh-7rem)] min-h-[540px]">
      {/* Chat Top Bar */}
      <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-orange-500/20 text-orange-400 flex items-center justify-center">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-semibold text-white">Genie Assistant</div>
            <div className="text-[11px] text-slate-400">
              Streaming SSE · Live MCP Tool Execution
            </div>
          </div>
        </div>
        <button
          disabled={streaming}
          onClick={onReset}
          className="px-2.5 py-1.5 rounded-lg text-xs text-slate-400 hover:text-white hover:bg-slate-800 flex items-center gap-1.5 transition cursor-pointer disabled:opacity-40"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          New Chat
        </button>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-4">
            <div className="w-12 h-12 rounded-2xl bg-orange-500/15 text-orange-400 flex items-center justify-center mb-3">
              <Sparkles className="w-6 h-6" />
            </div>
            <h2 className="text-base font-semibold text-white">
              What are you craving in {user.city}?
            </h2>
            <p className="text-xs text-slate-400 max-w-md mt-1">
              Genie automatically enforces your <span className="text-slate-200">{user.diet}</span>{' '}
              diet
              {user.allergens?.length ? (
                <>
                  {' '}
                  and blocks{' '}
                  <span className="text-red-300">{user.allergens.join(', ')}</span>
                </>
              ) : null}
              . Try one of these:
            </p>
            <div className="mt-5 grid sm:grid-cols-2 gap-2 w-full max-w-lg">
              {starterPrompts.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => onSend(prompt)}
                  className="text-left p-3 rounded-xl bg-slate-950/80 hover:bg-slate-800 border border-slate-800 hover:border-orange-500/50 text-xs text-slate-300 transition cursor-pointer"
                >
                  &ldquo;{prompt}&rdquo;
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === 'user';
            return (
              <div
                key={msg.id}
                className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
              >
                {!isUser && (
                  <div className="w-7 h-7 rounded-lg bg-orange-500/20 text-orange-400 flex items-center justify-center shrink-0 mt-0.5">
                    <Sparkles className="w-3.5 h-3.5" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    isUser
                      ? 'bg-orange-500 text-white'
                      : 'bg-slate-950/80 border border-slate-800 text-slate-200'
                  }`}
                >
                  {!isUser && <ToolTrace toolCalls={msg.toolCalls} />}

                  {msg.content ? (
                    <div className="whitespace-pre-wrap break-words">
                      {renderInlineFormatting(msg.content)}
                    </div>
                  ) : (
                    !isUser &&
                    msg.streaming && (
                      <div className="flex items-center gap-2 text-xs text-slate-400">
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-orange-400" />
                        Genie is thinking...
                      </div>
                    )
                  )}

                  {!isUser && msg.meta && (
                    <div className="mt-2 pt-1.5 border-t border-slate-800/80 flex items-center gap-3 text-[10px] text-slate-500 font-mono">
                      {msg.meta.latency_ms != null && <span>{msg.meta.latency_ms} ms</span>}
                      {msg.meta.total_tokens != null && (
                        <span>{msg.meta.total_tokens.toLocaleString()} tok</span>
                      )}
                    </div>
                  )}
                </div>

                {isUser && (
                  <div className="w-7 h-7 rounded-lg bg-slate-800 text-slate-300 flex items-center justify-center shrink-0 mt-0.5">
                    <User className="w-3.5 h-3.5" />
                  </div>
                )}
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input Bar */}
      <form onSubmit={handleSubmit} className="p-3 border-t border-slate-800 flex gap-2">
        {speechSupported && (
          <button
            type="button"
            onClick={toggleVoice}
            title={listening ? 'Stop listening' : 'Voice order'}
            className={`px-3 rounded-xl border transition cursor-pointer ${
              listening
                ? 'bg-red-500/20 border-red-500 text-red-300 animate-pulse'
                : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-white'
            }`}
          >
            {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>
        )}

        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={streaming}
          placeholder={
            listening
              ? 'Listening... speak your food order'
              : 'Ask Genie: "spicy veg under 300 in 30 mins" or "make it two"...'
          }
          className="flex-1 px-4 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-orange-500 disabled:opacity-60"
        />

        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-orange-500 hover:bg-orange-400 text-white text-sm font-medium flex items-center gap-1.5 transition cursor-pointer disabled:opacity-40"
        >
          {streaming ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Send className="w-4 h-4" />
          )}
        </button>
      </form>
    </div>
  );
}