import { PackageCheck, Check, Truck, ChefHat, CheckCircle2, XCircle, Radio } from 'lucide-react';

const STAGES = [
  { key: 'PLACED', label: 'Placed', icon: PackageCheck },
  { key: 'ACCEPTED', label: 'Accepted', icon: Check },
  { key: 'PREPARING', label: 'Preparing', icon: ChefHat },
  { key: 'OUT_FOR_DELIVERY', label: 'On the Way', icon: Truck },
  { key: 'DELIVERED', label: 'Delivered', icon: CheckCircle2 },
];

function stageIndex(status) {
  const idx = STAGES.findIndex((s) => s.key === status);
  return idx === -1 ? 0 : idx;
}

export default function OrderTracker({
  activeOrder,
  orders = [],
  streaming,
  onSelectOrder,
  onCancelOrder,
}) {
  const isCancelled = activeOrder?.status === 'CANCELLED';
  const currentIdx = activeOrder ? stageIndex(activeOrder.status) : -1;

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3.5">
      <div className="flex items-center justify-between">
        <div className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
          Order Tracking
        </div>
        {streaming && (
          <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400">
            <Radio className="w-3 h-3 animate-pulse" />
            Live SSE
          </span>
        )}
      </div>

      {activeOrder ? (
        <div className="space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="text-sm font-semibold text-white">
                {activeOrder.restaurant_name}
              </div>
              <div className="text-[11px] font-mono text-slate-400">
                {activeOrder.order_id} · ₹{activeOrder.total_amount}
              </div>
            </div>
            <span
              className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                isCancelled
                  ? 'bg-red-500/20 text-red-300'
                  : activeOrder.status === 'DELIVERED'
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-orange-500/20 text-orange-300'
              }`}
            >
              {activeOrder.status.replace(/_/g, ' ')}
            </span>
          </div>

          {isCancelled ? (
            <div className="p-2.5 rounded-xl bg-red-500/10 border border-red-500/30 flex items-center gap-2 text-xs text-red-300">
              <XCircle className="w-4 h-4 shrink-0" />
              Order was cancelled.
            </div>
          ) : (
            <div className="grid grid-cols-5 gap-1 pt-1">
              {STAGES.map((stage, idx) => {
                const Icon = stage.icon;
                const done = idx <= currentIdx;
                return (
                  <div key={stage.key} className="text-center">
                    <div
                      className={`mx-auto w-7 h-7 rounded-full flex items-center justify-center border ${
                        done
                          ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300'
                          : 'bg-slate-950 border-slate-800 text-slate-600'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                    <div
                      className={`text-[10px] mt-1 ${
                        done ? 'text-slate-200 font-medium' : 'text-slate-500'
                      }`}
                    >
                      {stage.label}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="text-xs text-slate-400 space-y-0.5 bg-slate-950/70 rounded-xl p-2.5">
            {activeOrder.items?.map((i) => (
              <div key={i.dish_id} className="flex justify-between">
                <span className="truncate">
                  {i.quantity}x {i.name}
                </span>
                <span className="text-slate-300">₹{i.price * i.quantity}</span>
              </div>
            ))}
          </div>

          {activeOrder.can_cancel && !isCancelled && activeOrder.status !== 'DELIVERED' && (
            <button
              onClick={() => onCancelOrder(activeOrder.order_id)}
              className="w-full py-1.5 rounded-lg border border-red-500/40 text-red-300 hover:bg-red-500/10 text-xs font-medium transition cursor-pointer"
            >
              Cancel Order
            </button>
          )}
        </div>
      ) : (
        <div className="text-xs text-slate-500 text-center py-3">
          No active orders yet. Confirm a cart preview to see live status transitions here.
        </div>
      )}

      {orders.length > 1 && (
        <div className="pt-2 border-t border-slate-800 space-y-1.5">
          <div className="text-[11px] text-slate-500 font-medium">Recent Orders</div>
          <div className="space-y-1 max-h-36 overflow-y-auto">
            {orders.slice(0, 5).map((o) => (
              <button
                key={o.order_id}
                onClick={() => onSelectOrder(o)}
                className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs flex items-center justify-between transition cursor-pointer ${
                  activeOrder?.order_id === o.order_id
                    ? 'bg-slate-800 text-white'
                    : 'bg-slate-950/60 text-slate-400 hover:bg-slate-800/60'
                }`}
              >
                <span className="truncate">{o.restaurant_name}</span>
                <span className="text-[10px] font-mono shrink-0 ml-2">
                  ₹{o.total_amount} · {o.status}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}