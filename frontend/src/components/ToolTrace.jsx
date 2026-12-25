import { useState } from 'react';
import { Wrench, CheckCircle2, XCircle, Loader2, ChevronDown, ChevronRight } from 'lucide-react';

export default function ToolTrace({ toolCalls = [] }) {
  const [expandedId, setExpandedId] = useState(null);

  if (!toolCalls.length) return null;

  return (
    <div className="mb-2.5 space-y-1.5">
      <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-400 font-medium">
        <Wrench className="w-3 h-3 text-orange-400" />
        MCP Tool Trace ({toolCalls.length})
      </div>
      <div className="space-y-1">
        {toolCalls.map((tc, idx) => {
          const key = tc.id || `${tc.name}-${idx}`;
          const isOpen = expandedId === key;
          const StatusIcon =
            tc.status === 'running'
              ? Loader2
              : tc.status === 'error'
              ? XCircle
              : CheckCircle2;
          const statusColor =
            tc.status === 'running'
              ? 'text-amber-400 animate-spin'
              : tc.status === 'error'
              ? 'text-red-400'
              : 'text-emerald-400';

          return (
            <div
              key={key}
              className="rounded-lg bg-slate-950/90 border border-slate-800 overflow-hidden"
            >
              <button
                type="button"
                onClick={() => setExpandedId(isOpen ? null : key)}
                className="w-full px-2.5 py-1.5 flex items-center justify-between text-xs hover:bg-slate-900/80 transition cursor-pointer"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <StatusIcon className={`w-3.5 h-3.5 shrink-0 ${statusColor}`} />
                  <span className="font-mono text-orange-300 font-medium">{tc.name}</span>
                  <span className="text-slate-500 truncate font-mono text-[11px]">
                    {JSON.stringify(tc.args || {})}
                  </span>
                </div>
                {isOpen ? (
                  <ChevronDown className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                ) : (
                  <ChevronRight className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                )}
              </button>

              {isOpen && (
                <div className="px-3 py-2 border-t border-slate-800/80 bg-slate-950 text-[11px] font-mono space-y-1.5">
                  <div>
                    <span className="text-slate-500">args: </span>
                    <span className="text-slate-300 break-all">
                      {JSON.stringify(tc.args || {}, null, 2)}
                    </span>
                  </div>
                  {tc.output_preview && (
                    <div>
                      <span className="text-slate-500">result: </span>
                      <span className="text-emerald-300/90 break-all">
                        {tc.output_preview}
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}