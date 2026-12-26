import { useState } from 'react';
import { Sparkles, ShieldCheck, ArrowRight, Loader2 } from 'lucide-react';
import { api, CITIES, DIETS, ALLERGENS } from '../api';

const DEMO_PERSONAS = [
  {
    label: 'Bengaluru · Veg · No Peanuts',
    desc: 'Budget ₹500 — great for spicy/fast delivery tests',
    profile: { city: 'Bengaluru', diet: 'veg', allergens: ['peanut'], budget: 500 },
  },
  {
    label: 'Mumbai · Jain · Budget ₹600',
    desc: 'Strict Jain filtering + no-onion/garlic safety',
    profile: { city: 'Mumbai', diet: 'jain', allergens: [], budget: 600 },
  },
  {
    label: 'Chennai · Non-Veg · No Shellfish',
    desc: 'Tests allergen refusal ("I want prawn curry")',
    profile: { city: 'Chennai', diet: 'nonveg', allergens: ['shellfish'], budget: 700 },
  },
];

export default function AuthView({ onAuthSuccess }) {
  const [mode, setMode] = useState('login');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    city: 'Bengaluru',
    address: 'Indiranagar 100ft Road',
    diet: 'veg',
    allergens: [],
    budget: 500,
  });

  const toggleAllergen = (a) => {
    setForm((prev) => ({
      ...prev,
      allergens: prev.allergens.includes(a)
        ? prev.allergens.filter((x) => x !== a)
        : [...prev.allergens, a],
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const parsedBudget = Number(form.budget);
      if (mode === 'signup' && (!Number.isFinite(parsedBudget) || parsedBudget < 50 || parsedBudget > 50000)) {
        setError('Budget must be between ₹50 and ₹50,000.');
        setLoading(false);
        return;
      }
      const res =
        mode === 'login'
          ? await api.login({ email: form.email, password: form.password })
          : await api.signup({ ...form, budget: parsedBudget });
      onAuthSuccess(res.token, res.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDemoPersona = async (persona) => {
    setError('');
    setLoading(true);
    try {
      const { token } = await api.evalToken(persona.profile);
      const user = await api.getMe(token);
      onAuthSuccess(token, user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-slate-950 via-slate-900 to-orange-950/30">
      <div className="w-full max-w-4xl grid md:grid-cols-2 gap-6">
        {/* Left: Brand & Instant Demo Personas */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-orange-500/15 text-orange-400 text-xs font-medium mb-4">
              <Sparkles className="w-3.5 h-3.5" />
              Twiggy Genie · LangGraph + MCP
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white">
              Order food by intent, not endless scrolling.
            </h1>
            <p className="text-slate-400 text-sm mt-3 leading-relaxed">
              Every search, cart mutation, and order placement is enforced at the MCP
              commerce boundary—strict diet & allergen filtering, live tool traces, and
              two-step checkout confirmation.
            </p>
          </div>

          <div className="mt-6 space-y-2.5">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              1-Click Instant Demo Profiles
            </div>
            {DEMO_PERSONAS.map((p) => (
              <button
                key={p.label}
                disabled={loading}
                onClick={() => handleDemoPersona(p)}
                className="w-full text-left p-3 rounded-xl bg-slate-800/70 hover:bg-slate-800 border border-slate-700/70 hover:border-orange-500/50 transition flex items-center justify-between group cursor-pointer disabled:opacity-50"
              >
                <div>
                  <div className="text-sm font-medium text-slate-100">{p.label}</div>
                  <div className="text-xs text-slate-400">{p.desc}</div>
                </div>
                <ArrowRight className="w-4 h-4 text-slate-500 group-hover:text-orange-400 transition shrink-0" />
              </button>
            ))}
          </div>
        </div>

        {/* Right: Login / Signup Form */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6">
          <div className="flex gap-2 p-1 bg-slate-950 rounded-xl mb-5">
            {['login', 'signup'].map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError('');
                }}
                className={`flex-1 py-2 text-sm font-medium rounded-lg transition cursor-pointer ${
                  mode === m
                    ? 'bg-orange-500 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {m === 'login' ? 'Sign In' : 'Create Account'}
              </button>
            ))}
          </div>

          {error && (
            <div className="mb-4 p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-300 text-xs">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === 'signup' && (
              <div>
                <label className="text-xs text-slate-400">Name</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="Aarav Sharma"
                  className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
                />
              </div>
            )}

            <div>
              <label className="text-xs text-slate-400">Email</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="you@example.com"
                className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
              />
            </div>

            <div>
              <label className="text-xs text-slate-400">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                placeholder="Min 6 characters"
                className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
              />
            </div>

            {mode === 'signup' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-slate-400">City</label>
                    <select
                      value={form.city}
                      onChange={(e) => setForm({ ...form, city: e.target.value })}
                      className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Diet</label>
                    <select
                      value={form.diet}
                      onChange={(e) => setForm({ ...form, diet: e.target.value })}
                      className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
                    >
                      {DIETS.map((d) => (
                        <option key={d} value={d}>
                          {d}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div className="col-span-2">
                    <label className="text-xs text-slate-400">Delivery Address</label>
                    <input
                      value={form.address}
                      onChange={(e) => setForm({ ...form, address: e.target.value })}
                      className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Budget (₹)</label>
                    <input
                      type="number"
                      min={50}
                      max={50000}
                      value={form.budget}
                      onChange={(e) => setForm({ ...form, budget: e.target.value })}
                      className="mt-1 w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 text-sm focus:outline-none focus:border-orange-500"
                    />
                  </div>
                </div>

                <div>
                  <label className="text-xs text-slate-400 block mb-1.5">Allergens</label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGENS.map((a) => {
                      const active = form.allergens.includes(a);
                      return (
                        <button
                          key={a}
                          type="button"
                          onClick={() => toggleAllergen(a)}
                          className={`px-2.5 py-1 rounded-full text-xs border transition cursor-pointer ${
                            active
                              ? 'bg-red-500/20 border-red-500/60 text-red-200'
                              : 'bg-slate-950 border-slate-800 text-slate-400 hover:border-slate-600'
                          }`}
                        >
                          {a.replace('_', ' ')}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-orange-500 hover:bg-orange-400 text-white font-medium text-sm transition flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
            >
              {loading && <Loader2 className="w-4 h-4 animate-spin" />}
              {mode === 'login' ? 'Sign In to Genie' : 'Create Account'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}