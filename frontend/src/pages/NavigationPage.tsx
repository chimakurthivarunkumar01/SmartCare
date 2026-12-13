import { useEffect, useState } from "react";
import { MapPinned, Navigation, RefreshCw } from "lucide-react";
import { api, getErrorMessage } from "../api";
import { useLanguage } from "../i18n";

interface LocationItem {
  id: number;
  name: string;
  category: string;
  directions: string;
  accessibility_route: string | null;
  qr_code: string | null;
}

export function NavigationPage() {
  const { language } = useLanguage();
  const [locations, setLocations] = useState<LocationItem[]>([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<LocationItem | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(search = query) {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get<LocationItem[]>("/navigation/locations", {
        params: { query: search, language },
      });
      setLocations(data);
      if (selected) {
        setSelected(data.find((item) => item.id === selected.id) ?? null);
      }
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [language]);

  return (
    <div className="space-y-6">
      <header>
        <p className="eyebrow text-brand">Indoor navigation</p>
        <h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Find a hospital location</h1>
        <p className="mt-1 text-sm text-muted">Manually configured directions only; live indoor positioning is not claimed.</p>
      </header>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <div className="flex gap-2">
          <label className="sr-only" htmlFor="location-search">Search locations</label>
          <input id="location-search" className="field-input" value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void load(query); }} placeholder="Department, laboratory, pharmacy, emergency, ward..." />
          <button className="button-primary shrink-0" onClick={() => void load(query)}><RefreshCw size={16} /> Search</button>
        </div>
        {loading ? (
          <p className="mt-4 text-sm text-muted">Loading locations...</p>
        ) : locations.length === 0 ? (
          <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No manually configured locations match this search.</p>
        ) : (
          <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {locations.map((location) => (
              <button key={location.id} type="button" onClick={() => setSelected(location)} className={`rounded-xl border p-4 text-left transition ${selected?.id === location.id ? "border-brand bg-[#edf6f3]" : "border-line bg-white hover:border-brand"}`}>
                <div className="flex items-start gap-3">
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-canvas text-brand"><MapPinned size={18} /></span>
                  <div><p className="font-semibold">{location.name}</p><p className="mt-1 text-xs capitalize text-muted">{location.category}</p></div>
                </div>
              </button>
            ))}
          </div>
        )}
      </section>
      {selected && (
        <section className="rounded-2xl border border-[#d1e8e2] bg-white p-5 shadow-soft">
          <div className="flex items-center gap-3"><Navigation className="text-brand" size={20} /><div><p className="eyebrow text-brand">Directions</p><h2 className="mt-1 font-semibold">{selected.name}</h2></div></div>
          <p className="mt-4 text-sm leading-6">{selected.directions}</p>
          {selected.accessibility_route && <p className="mt-4 rounded-lg bg-canvas p-3 text-sm"><strong>Accessibility route:</strong> {selected.accessibility_route}</p>}
          {selected.qr_code && <p className="mt-3 text-xs text-muted">QR route reference: {selected.qr_code}</p>}
        </section>
      )}
    </div>
  );
}
