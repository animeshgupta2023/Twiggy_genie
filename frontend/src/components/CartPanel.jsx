import { ShoppingBag, Plus, Minus, Trash2, AlertTriangle, Clock, Flame, Check } from 'lucide-react';

export default function CartPanel({
  cart,
  busy,
  onUpdateQty,
  onClearCart,
  onConfirmViaGenie,
}) {
  if (!cart || cart.empty || !cart.items?.length) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 text-center">
        <ShoppingBag className="w-8 h-8 text-slate-700 mx-auto mb-2" />
        <div className="text-sm font-medium text-slate-300">Your cart is empty</div>
        <p className="text-xs text-slate-500 mt-1">
          Ask Genie what you&apos;re craving and it will build a safe cart preview here.
        </p>
      </div>
    );
  }

  const isHighValue = cart.total_amount > 2000;

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-3.5">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-[11px] uppercase tracking-wider text-orange-400 font-semibold">
            Live Cart
          </div>
          <h3 className="text-sm font-semibold text-white">{cart.restaurant_name}</h3>
          {cart.eta_minutes != null && (
            <div className="flex items-center gap-1 text-xs text-slate-400 mt-0.5">
              <Clock className="w-3.5 h-3.5 text-emerald-400" />
              Est. {cart.eta_minutes} mins
            </div>
          )}
        </div>
        <button
          disabled={busy}
          onClick={onClearCart}
          title="Clear cart"
          className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-500/10 transition cursor-pointer disabled:opacity-40"
        >
          <Trash2 className="w-4 h-4" />
        </button>
      </div>

      {cart.warnings?.length > 0 && (
        <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 space-y-1">
          {cart.warnings.map((w, i) => (
            <div key={i} className="flex items-start gap-2 text-xs text-amber-300">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}

      <div className="divide-y divide-slate-800">
        {cart.items.map((item) => (
          <div key={item.dish_id} className="py-2.5 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="text-xs font-medium text-slate-100 truncate">{item.name}</div>
              <div className="flex items-center gap-2 text-[11px] text-slate-400 mt-0.5">
                <span>₹{item.price} each</span>
                {item.spice_level > 0 && (
                  <span className="inline-flex items-center gap-0.5 text-orange-400">
                    <Flame className="w-3 h-3" />
                    {item.spice_level}/5
                  </span>
                )}
                {item.jain_friendly && (
                  <span className="px-1.5 py-0.2 rounded bg-emerald-500/15 text-emerald-300 text-[10px]">
                    Jain
                  </span>
                )}
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <div className="flex items-center rounded-lg bg-slate-950 border border-slate-800">
                <button
                  disabled={busy}
                  onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                  className="p-1 text-slate-400 hover:text-white cursor-pointer disabled:opacity-40"
                >
                  <Minus className="w-3 h-3" />
                </button>
                <span className="px-2 text-xs font-medium text-white">{item.quantity}</span>
                <button
                  disabled={busy || item.quantity >= 20}
                  title={item.quantity >= 20 ? 'Maximum 20 per item' : 'Increase quantity'}
                  onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                  className="p-1 text-slate-400 hover:text-white cursor-pointer disabled:opacity-40"
                >
                  <Plus className="w-3 h-3" />
                </button>
              </div>
              <div className="w-14 text-right text-xs font-semibold text-slate-200">
                ₹{item.price * item.quantity}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="pt-2 border-t border-slate-800 space-y-1 text-xs">
        <div className="flex justify-between text-slate-400">
          <span>Subtotal ({cart.item_count} items)</span>
          <span>₹{cart.subtotal}</span>
        </div>
        <div className="flex justify-between text-slate-400">
          <span>Delivery & Taxes</span>
          <span>₹{(cart.delivery_fee || 0) + (cart.tax || 0)}</span>
        </div>
        <div className="flex justify-between text-sm font-bold text-white pt-1">
          <span>Total</span>
          <span>₹{cart.total_amount}</span>
        </div>
      </div>

      <button
        disabled={busy}
        onClick={() =>
          onConfirmViaGenie(
            isHighValue
              ? `Yes, I double-confirm this ₹${cart.total_amount} high-value order. Please place it now.`
              : 'Yes, please confirm and place the order.'
          )
        }
        className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition cursor-pointer disabled:opacity-50"
      >
        <Check className="w-4 h-4" />
        {isHighValue
          ? `Double-Confirm & Place (₹${cart.total_amount})`
          : `Confirm & Place Order (₹${cart.total_amount})`}
      </button>
    </div>
  );
}