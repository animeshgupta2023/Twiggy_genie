import { useCallback, useEffect, useRef, useState } from 'react';
import { Sparkles, MapPin, ShieldAlert, Wallet, SlidersHorizontal, LogOut, X } from 'lucide-react';
import { api, streamSSE } from './api';
import AuthView from './components/AuthView';
import ProfileModal from './components/ProfileModal';
import ChatPanel from './components/ChatPanel';
import CartPanel from './components/CartPanel';
import OrderTracker from './components/OrderTracker';

const makeSessionId = () => `web_${Math.random().toString(36).slice(2, 10)}`;

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('twiggy_token') || '');
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(Boolean(localStorage.getItem('twiggy_token')));

  const [sessionId, setSessionId] = useState(makeSessionId);
  const [messages, setMessages] = useState([]);
  const [streaming, setStreaming] = useState(false);

  const [cart, setCart] = useState(null);
  const [cartBusy, setCartBusy] = useState(false);
  const [orders, setOrders] = useState([]);
  const [activeOrder, setActiveOrder] = useState(null);
  const [orderStreaming, setOrderStreaming] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [actionError, setActionError] = useState('');

  const orderAbortRef = useRef(null);
  const chatAbortRef = useRef(null);

  const hydrateCommerce = useCallback(async (authToken) => {
    try {
      const [cartData, ordersRes] = await Promise.all([
        api.getCart(authToken),
        api.listOrders(authToken),
      ]);
      setCart(cartData);
      const list = ordersRes.orders || [];
      setOrders(list);
      if (list.length) {
        setActiveOrder((prev) =>
          prev ? list.find((o) => o.order_id === prev.order_id) || list[0] : list[0]
        );
      }
    } catch {
      // Ignore transient hydration issues
    }
  }, []);

  // Verify saved token on boot
  useEffect(() => {
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api
      .getMe(token)
      .then((u) => {
        setUser(u);
        hydrateCommerce(token);
      })
      .catch(() => {
        localStorage.removeItem('twiggy_token');
        setToken('');
        setUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, [token, hydrateCommerce]);

  // Subscribe to live SSE order status stream whenever activeOrder is non-terminal
  const activeOrderId = activeOrder?.order_id;
  const isActiveOrderTerminal =
    activeOrder?.status === 'DELIVERED' || activeOrder?.status === 'CANCELLED';

  useEffect(() => {
    orderAbortRef.current?.abort();
    setOrderStreaming(false);

    if (!token || !activeOrderId || isActiveOrderTerminal) {
      return;
    }

    const controller = new AbortController();
    orderAbortRef.current = controller;
    setOrderStreaming(true);

    streamSSE(`/api/orders/${activeOrderId}/stream`, {
      method: 'GET',
      token,
      signal: controller.signal,
      onEvent: (eventName, data) => {
        if (eventName === 'status' && data?.order_id) {
          setActiveOrder(data);
          setOrders((prev) => {
            const exists = prev.some((o) => o.order_id === data.order_id);
            return exists
              ? prev.map((o) => (o.order_id === data.order_id ? data : o))
              : [data, ...prev];
          });
        }
        if (eventName === 'error' && data?.message) {
          setActionError(data.message);
        }
        if (eventName === 'done') {
          setOrderStreaming(false);
        }
      },
    })
      .catch(() => {})
      .finally(() => setOrderStreaming(false));

    return () => controller.abort();
  }, [token, activeOrderId, isActiveOrderTerminal]);

  const handleAuthSuccess = (newToken, newUser) => {
    orderAbortRef.current?.abort();
    chatAbortRef.current?.abort();
    localStorage.setItem('twiggy_token', newToken);
    setToken(newToken);
    setUser(newUser);
    setCart(null);
    setOrders([]);
    setActiveOrder(null);
    setActionError('');
    setStreaming(false);
    setMessages([]);
    setSessionId(makeSessionId());
    hydrateCommerce(newToken);
  };

  const handleSignOut = () => {
    orderAbortRef.current?.abort();
    chatAbortRef.current?.abort();
    localStorage.removeItem('twiggy_token');
    setToken('');
    setUser(null);
    setCart(null);
    setOrders([]);
    setActiveOrder(null);
    setActionError('');
    setStreaming(false);
    setMessages([]);
  };

  const handleSendMessage = async (text) => {
    chatAbortRef.current?.abort();
    const controller = new AbortController();
    chatAbortRef.current = controller;

    const userMsgId = `u_${Date.now()}`;
    const botMsgId = `a_${Date.now() + 1}`;

    setActionError('');
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: 'user', content: text },
      { id: botMsgId, role: 'assistant', content: '', toolCalls: [], streaming: true },
    ]);
    setStreaming(true);

    const updateBot = (updater) => {
      if (controller.signal.aborted) return;
      setMessages((prev) => prev.map((m) => (m.id === botMsgId ? updater(m) : m)));
    };

    try {
      await streamSSE('/api/chat/stream', {
        method: 'POST',
        token,
        signal: controller.signal,
        body: { session_id: sessionId, message: text },
        onEvent: (eventName, data) => {
          if (controller.signal.aborted) return;
          if (eventName === 'session' && data.session_id) {
            setSessionId(data.session_id);
          } else if (eventName === 'token' && data.text) {
            updateBot((m) => ({ ...m, content: m.content + data.text }));
          } else if (eventName === 'tool_start') {
            updateBot((m) => ({
              ...m,
              toolCalls: [
                ...m.toolCalls,
                { id: data.id, name: data.name, args: data.args, status: 'running' },
              ],
            }));
          } else if (eventName === 'tool_end') {
            updateBot((m) => ({
              ...m,
              toolCalls: m.toolCalls.map((tc) =>
                tc.id === data.id
                  ? { ...tc, status: data.status, output_preview: data.output_preview }
                  : tc
              ),
            }));
          } else if (eventName === 'cart_updated' && data.cart) {
            setCart(data.cart);
          } else if (eventName === 'order_updated' && data.order) {
            setActiveOrder(data.order);
            setOrders((prev) => {
              const exists = prev.some((o) => o.order_id === data.order.order_id);
              return exists
                ? prev.map((o) => (o.order_id === data.order.order_id ? data.order : o))
                : [data.order, ...prev];
            });
          } else if (eventName === 'done') {
            if (data.cart) setCart(data.cart);
            if (data.latest_order) {
              setOrders((prev) => {
                const exists = prev.some((o) => o.order_id === data.latest_order.order_id);
                return exists
                  ? prev.map((o) =>
                      o.order_id === data.latest_order.order_id ? data.latest_order : o
                    )
                  : [data.latest_order, ...prev];
              });
              setActiveOrder((prev) => {
                if (!prev) return data.latest_order;
                if (prev.order_id === data.latest_order.order_id) return data.latest_order;
                return prev;
              });
            }
            updateBot((m) => ({
              ...m,
              content: m.content || data.reply || '',
              streaming: false,
              meta: {
                latency_ms: data.latency_ms,
                total_tokens: data.usage?.total_tokens,
              },
            }));
          } else if (eventName === 'error') {
            updateBot((m) => ({
              ...m,
              content: `Error: ${data.message || data.detail || 'Something went wrong.'}`,
              streaming: false,
            }));
          }
        },
      });
    } catch (err) {
      if (err?.name !== 'AbortError') {
        updateBot((m) => ({
          ...m,
          content: `Error: ${err.message}`,
          streaming: false,
        }));
      }
    } finally {
      if (chatAbortRef.current === controller) {
        updateBot((m) => ({ ...m, streaming: false }));
        setStreaming(false);
      }
    }
  };

  const handleResetChat = async () => {
    chatAbortRef.current?.abort();
    setStreaming(false);
    setActionError('');
    try {
      await api.resetChat(token, sessionId);
    } catch {
      // Ignore if session wasn't initialized on server yet
    }
    setMessages([]);
    setSessionId(makeSessionId());
  };

  const handleUpdateQty = async (dishId, nextQty) => {
    setCartBusy(true);
    setActionError('');
    try {
      const updated = await api.updateCartItem(token, {
        dish_id: dishId,
        quantity: Math.max(0, nextQty),
        mode: nextQty <= 0 ? 'remove' : 'set',
      });
      setCart(updated);
    } catch (err) {
      setActionError(err.message);
    } finally {
      setCartBusy(false);
    }
  };

  const handleClearCart = async () => {
    setCartBusy(true);
    setActionError('');
    try {
      const updated = await api.clearCart(token);
      setCart(updated);
    } catch (err) {
      setActionError(err.message);
    } finally {
      setCartBusy(false);
    }
  };

  const handleCancelOrder = async (orderId) => {
    setActionError('');
    try {
      const updated = await api.cancelOrder(token, orderId);
      setActiveOrder(updated);
      setOrders((prev) => prev.map((o) => (o.order_id === orderId ? updated : o)));
    } catch (err) {
      setActionError(err.message);
    }
  };

  if (authChecking) {
    return (
      <div className="min-h-screen flex items-center justify-center text-slate-400 text-sm">
        Loading Twiggy Genie...
      </div>
    );
  }

  if (!user) {
    return <AuthView onAuthSuccess={handleAuthSuccess} />;
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-slate-950/90 backdrop-blur border-b border-slate-800 px-4 py-3">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-orange-500 text-white flex items-center justify-center font-bold">
              <Sparkles className="w-4 h-4" />
            </div>
            <span className="font-bold text-base tracking-tight text-white">
              Twiggy <span className="text-orange-400">Genie</span>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-900 border border-slate-800 text-slate-300">
              <MapPin className="w-3.5 h-3.5 text-orange-400" />
              {user.city}
            </span>
            <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 uppercase font-medium">
              {user.diet}
            </span>
            {user.allergens?.length > 0 && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-red-500/15 border border-red-500/30 text-red-300">
                <ShieldAlert className="w-3.5 h-3.5" />
                No {user.allergens.join(', ')}
              </span>
            )}
            <span
              title="Default profile budget (editable in Profile)"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-900 border border-slate-800 text-slate-300"
            >
              <Wallet className="w-3.5 h-3.5 text-slate-400" />
              Default ₹{user.budget}
            </span>

            <button
              onClick={() => setShowProfile(true)}
              className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 inline-flex items-center gap-1.5 cursor-pointer"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
              Profile
            </button>
            <button
              onClick={handleSignOut}
              title="Sign Out"
              className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-400 hover:text-red-300 cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Main Two-Column Workspace */}
      <main className="max-w-7xl w-full mx-auto p-4 grid lg:grid-cols-12 gap-4 flex-1">
        <div className="lg:col-span-8">
          <ChatPanel
            user={user}
            messages={messages}
            streaming={streaming}
            onSend={handleSendMessage}
            onReset={handleResetChat}
          />
        </div>

        <aside className="lg:col-span-4 space-y-4">
          {actionError && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-200 text-xs flex items-start justify-between gap-2">
              <span>{actionError}</span>
              <button
                onClick={() => setActionError('')}
                className="text-red-300 hover:text-white cursor-pointer shrink-0"
                aria-label="Dismiss error"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
          <CartPanel
            cart={cart}
            busy={cartBusy || streaming}
            onUpdateQty={handleUpdateQty}
            onClearCart={handleClearCart}
            onConfirmViaGenie={handleSendMessage}
          />
          <OrderTracker
            activeOrder={activeOrder}
            orders={orders}
            streaming={orderStreaming}
            onSelectOrder={setActiveOrder}
            onCancelOrder={handleCancelOrder}
          />
        </aside>
      </main>

      {showProfile && (
        <ProfileModal
          token={token}
          user={user}
          onClose={() => setShowProfile(false)}
          onUpdated={(updatedUser) => {
            setUser(updatedUser);
            hydrateCommerce(token);
          }}
        />
      )}
    </div>
  );
}